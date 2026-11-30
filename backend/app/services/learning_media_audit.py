"""Read-only diagnostic for the learning image / assessment data-loss bug.

Until this release, every save from the course editor sent no
``heroMediaId`` and an empty ``finalAssessment`` (the payload was mapped
twice), so a course saved in the editor lost its cover and its final
assessment. This module finds candidates for review. It only runs SELECTs
and file-existence checks: it never writes to the database, never touches
files and never assigns a replacement image.

A missing cover or an empty assessment is NOT proof of data loss: many
courses never had either. Each finding carries the evidence available so a
person can decide (see ``LEARNING_MEDIA_RECOVERY.md``).
"""
import os

from flask import current_app
from sqlalchemy import func

from app.extensions import db

EDITOR_SAVE_ACTIONS = ("learning.update",)


def _file_ok(path):
    return bool(path) and os.path.isfile(path)


def _media_files_missing(media):
    missing = [] if _file_ok(media.file_path) else ["original"]
    missing += [v.variant for v in media.variants if not _file_ok(v.file_path)]
    return missing


def _path_for_url(url):
    """Map a stored /media/... URL back to a path under MEDIA_ROOT."""
    base = (current_app.config.get("MEDIA_URL") or "/media/").rstrip("/") + "/"
    if not url or not url.startswith(base):
        return None
    return os.path.join(current_app.config["MEDIA_ROOT"], url[len(base):])


def _editor_saves():
    from app.models.audit import AuditLog

    rows = (db.session.query(AuditLog.entity_id, func.count(AuditLog.id), func.max(AuditLog.created_at))
            .filter(AuditLog.entity_type == "LearningProgram", AuditLog.action.in_(EDITOR_SAVE_ACTIONS))
            .group_by(AuditLog.entity_id).all())
    return {str(entity_id): (count, last) for entity_id, count, last in rows}


def _course_row(program, saves):
    count, last = saves.get(str(program.id), (0, None))
    return {"id": program.id, "slug": program.slug, "title": program.title, "status": program.status,
            "editorSaves": count, "lastEditorSave": last.isoformat() if last else None,
            "updatedAt": program.updated_at.isoformat() if getattr(program, "updated_at", None) else None}


def _image_blocks(blocks):
    for index, block in enumerate(blocks or [], start=1):
        if isinstance(block, dict) and block.get("type") == "image":
            yield index, block


def _check_blocks(owner, field, blocks, media_by_id):
    problems = []
    for index, block in _image_blocks(blocks):
        ref = block.get("media") if isinstance(block.get("media"), dict) else {}
        media_id, url = ref.get("id"), ref.get("mediaPath") or block.get("mediaPath")
        if media_id is not None:
            media = media_by_id.get(media_id)
            if media is None:
                problems.append({**owner, "field": field, "block": index, "mediaId": media_id, "problem": "media record missing"})
            elif _media_files_missing(media):
                problems.append({**owner, "field": field, "block": index, "mediaId": media_id,
                                 "problem": f"files missing: {', '.join(_media_files_missing(media))}"})
        elif url:
            path = _path_for_url(url)
            if path is not None and not _file_ok(path):
                problems.append({**owner, "field": field, "block": index, "url": url, "problem": "file missing (no media id)"})
        else:
            problems.append({**owner, "field": field, "block": index, "problem": "image block without an image"})
    return problems


def run_learning_media_audit():
    from app.models.article import Article
    from app.models.learning import LearningLesson, LearningPath, LearningProgram
    from app.models.learning_enrollment import LearningEnrollment
    from app.models.media import Media

    saves = _editor_saves()
    media_by_id = {m.id: m for m in Media.query.all()}
    programs = LearningProgram.query.order_by(LearningProgram.id).all()

    attempted = dict(
        db.session.query(LearningEnrollment.learning_program_id, func.count(LearningEnrollment.id))
        .filter((LearningEnrollment.final_assessment_best_score.isnot(None))
                | (LearningEnrollment.final_assessment_passed_at.isnot(None)))
        .group_by(LearningEnrollment.learning_program_id).all()
    )

    courses_without_cover, empty_assessments, broken_covers = [], [], []
    for program in programs:
        row = _course_row(program, saves)
        if program.hero_media_id is None:
            row["evidence"] = ("saved in the editor at least once: the cover may have been cleared"
                               if row["editorSaves"] else "never saved in the editor after creation")
            courses_without_cover.append(row)
        else:
            media = media_by_id.get(program.hero_media_id)
            missing = _media_files_missing(media) if media else ["record"]
            if missing:
                broken_covers.append({**row, "mediaId": program.hero_media_id, "missing": missing})
        if not program.final_assessment:
            learners = attempted.get(program.id, 0)
            evidence = []
            if learners:
                evidence.append(f"{learners} learner(s) have a final-assessment score or pass recorded")
            if row["editorSaves"]:
                evidence.append("saved in the editor at least once")
            if evidence:  # an empty assessment with no evidence is normal: most courses have none
                empty_assessments.append({**row, "learnersWithScores": learners, "evidence": "; ".join(evidence),
                                          "strongSignal": bool(learners)})

    broken_paths = []
    for path in LearningPath.query.filter(LearningPath.hero_media_id.isnot(None)).all():
        media = media_by_id.get(path.hero_media_id)
        missing = _media_files_missing(media) if media else ["record"]
        if missing:
            broken_paths.append({"id": path.id, "slug": path.slug, "title": path.title, "mediaId": path.hero_media_id, "missing": missing})

    broken_thumbnails, broken_blocks = [], []
    for lesson in LearningLesson.query.order_by(LearningLesson.id).all():
        owner = {"type": "lesson", "id": lesson.id, "title": lesson.title,
                 "course": lesson.module.program.slug if lesson.module and lesson.module.program else None}
        if lesson.thumbnail_media_id is not None:
            media = media_by_id.get(lesson.thumbnail_media_id)
            missing = _media_files_missing(media) if media else ["record"]
            if missing:
                broken_thumbnails.append({**owner, "mediaId": lesson.thumbnail_media_id, "missing": missing})
        broken_blocks += _check_blocks(owner, "content", lesson.content, media_by_id)
    for program in programs:
        broken_blocks += _check_blocks({"type": "course", "id": program.id, "title": program.title}, "overview", program.overview, media_by_id)
    for path in LearningPath.query.all():
        broken_blocks += _check_blocks({"type": "path", "id": path.id, "title": path.title}, "description", path.description, media_by_id)
    for article in Article.query.order_by(Article.id).all():
        broken_blocks += _check_blocks({"type": "article", "id": article.id, "title": article.title, "slug": article.slug},
                                       "content", article.content, media_by_id)

    media_missing_files = [
        {"id": m.id, "originalFilename": m.original_filename, "missing": _media_files_missing(m)}
        for m in media_by_id.values() if _media_files_missing(m)
    ]
    return {
        "coursesWithoutCover": courses_without_cover,
        "coursesWithBrokenCover": broken_covers,
        "coursesWithEmptyAssessmentAndEvidence": empty_assessments,
        "mediaWithMissingFiles": sorted(media_missing_files, key=lambda r: r["id"]),
        "pathsWithBrokenImage": broken_paths,
        "lessonsWithBrokenThumbnail": broken_thumbnails,
        "brokenEmbeddedImages": broken_blocks,
    }
