"""Platform hardening Batch B4: optimistic concurrency for a course curriculum.

The curriculum (modules, lessons, module assessments) is saved as one tree
with PUT /learning/admin/programs/<id>/curriculum, and saving it doesn't
change the program row, so the program's updated_at can't tell whether the
curriculum changed. Instead the version is a hash of everything the
curriculum save writes, computed from the database: any save by another
admin or tab (including a removal or a reorder) changes it. No migration.
"""
import hashlib
import json

from app.utils.responses import ApiError

_LESSON_FIELDS = ("id", "title", "lesson_type", "summary", "content", "article_id", "resource_id", "external_url",
                  "duration_minutes", "is_preview", "sort_order", "video_provider", "transcript", "captions_url",
                  "thumbnail_media_id")


def curriculum_version(program):
    tree = []
    for module in sorted(program.modules, key=lambda m: (m.sort_order or 0, m.id or 0)):
        lessons = sorted(module.lessons, key=lambda lesson: (lesson.sort_order or 0, lesson.id or 0))
        tree.append({
            "id": module.id, "title": module.title, "description": module.description, "sort_order": module.sort_order,
            "assessment": getattr(module, "assessment", None),
            "lessons": [{f: getattr(lesson, f, None) for f in _LESSON_FIELDS} for lesson in lessons],
        })
    raw = json.dumps(tree, sort_keys=True, default=str, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def check_curriculum_version(program, payload):
    """Pops `expectedCurriculumVersion` (optional: older clients keep working)
    and refuses the save with 409 edit_conflict when the curriculum changed."""
    expected = payload.pop("expectedCurriculumVersion", None) if isinstance(payload, dict) else None
    if not expected:
        return
    if not isinstance(expected, str):
        raise ApiError("expectedCurriculumVersion must be text.", 422, code="validation_error")
    # Serialise curriculum saves of this course (row lock on the program), then
    # hash the committed tree, not what this request read before waiting.
    from app.extensions import db
    from app.services.edit_conflicts import lock_for_update

    lock_for_update(program)
    db.session.expire_all()
    current = curriculum_version(program)
    if expected != current:
        raise ApiError(
            "This curriculum was changed by someone else (or in another tab) after you opened it. "
            "Your changes are still in the editor and have not been saved.",
            409, code="edit_conflict", errors={"currentVersion": current},
        )
