"""Learning image persistence and Media Library delete protection.

Regression suite for the course editor bug (every save sent no cover and an
empty final assessment), the partial-update safeguards on the course, path
and curriculum endpoints, and the reference-checked, post-commit media
delete (app/services/media.py, app/services/media_usage.py).
"""
import io
import os
from datetime import date

import pytest
from PIL import Image

from tests.conftest import auth_headers
from tests.test_learning_cms import _base_payload, editor_token, instructor_slug  # noqa: F401

QUESTIONS = [
    {"id": "q1", "prompt": "Leaders listen first?", "kind": "true_false", "explanation": "Listening builds trust.",
     "options": [{"id": "true", "text": "True", "correct": True}, {"id": "false", "text": "False"}]},
    {"id": "q2", "prompt": "Pick the strategy", "kind": "single", "explanation": "B is the plan.",
     "options": [{"id": "a", "text": "Hope"}, {"id": "b", "text": "Plan", "correct": True}]},
]
LONG_CREDIT = ("Photograph by Example Photographer for Women Shaping Futures, 2026. Licensed CC BY 4.0. Source: "
               "https://archive.example.org/collections/" + "x" * 120 + " — colour corrected for web display.")


@pytest.fixture()
def media_root(app, tmp_path):
    app.config["MEDIA_ROOT"] = str(tmp_path)
    app.config["MEDIA_URL"] = "/media"
    return tmp_path


def _upload(client, h, alt="Cover alt", caption="", credit="Photo: Example"):
    buf = io.BytesIO()
    Image.new("RGB", (800, 600), (120, 60, 70)).save(buf, "PNG")
    data = {"file": (io.BytesIO(buf.getvalue()), "c.png", "image/png"), "alt_text": alt, "credit": credit}
    if caption:
        data["caption"] = caption
    res = client.post("/api/v1/media/upload", headers=h, content_type="multipart/form-data", data=data)
    assert res.status_code == 201, res.get_json()
    return res.get_json()["data"]


def _files(app, media_id):
    from app.extensions import db
    from app.models.media import Media

    with app.app_context():
        media = db.session.get(Media, media_id)
        return [media.file_path] + [v.file_path for v in media.variants]


def _editor_payload(instructor, **overrides):
    """What the editor sends (utils/learningProgramPayload.js)."""
    fields = {"finalAssessment": QUESTIONS, "finalAssessmentRequired": True, "finalAssessmentPassingScore": 80}
    fields.update(overrides)
    return _base_payload(instructor, **fields)


def _admin(client, h, pid):
    return client.get(f"/api/v1/learning/admin/programs/{pid}", headers=h).get_json()["data"]


def _hero_id(data):
    return (data.get("hero_media") or {}).get("id")


def _patch(client, h, pid, payload):
    res = client.patch(f"/api/v1/learning/admin/programs/{pid}", json=payload, headers=h)
    assert res.status_code == 200, res.get_json()
    return res.get_json()["data"]


@pytest.fixture()
def course(client, editor_token, instructor_slug, media_root):  # noqa: F811
    h = auth_headers(editor_token)
    cover = _upload(client, h)
    res = client.post("/api/v1/learning/admin/programs", json=_editor_payload(instructor_slug, heroMediaId=cover["id"]), headers=h)
    assert res.status_code == 201, res.get_json()
    return {"h": h, "id": res.get_json()["data"]["id"], "cover": cover, "instructor": instructor_slug}


# --- course cover + final assessment -----------------------------------------


def test_create_persists_cover_and_assessment(client, course):
    data = _admin(client, course["h"], course["id"])
    assert _hero_id(data) == course["cover"]["id"]
    assert data["hero_media"]["alt_text"] == "Cover alt"
    assert [q["prompt"] for q in data["final_assessment"]] == [q["prompt"] for q in QUESTIONS]
    assert data["final_assessment"][0]["explanation"] == "Listening builds trust."
    assert data["final_assessment"][1]["options"][1]["correct"] is True
    assert data["final_assessment_required"] is True
    assert data["final_assessment_passing_score"] == 80


def test_untouched_save_draft_preserves_every_field(client, course):
    h, pid = course["h"], course["id"]
    before = _admin(client, h, pid)
    after = _patch(client, h, pid, _editor_payload(course["instructor"], heroMediaId=course["cover"]["id"]))
    for key in ("title", "hero_media", "final_assessment", "final_assessment_required", "final_assessment_passing_score",
                "overview", "learning_outcomes", "audience", "access_type", "status"):
        assert after[key] == before[key], key


def test_saving_an_unrelated_field_keeps_cover_and_assessment(client, course):
    h, pid = course["h"], course["id"]
    after = _patch(client, h, pid, _editor_payload(course["instructor"], heroMediaId=course["cover"]["id"], subtitle="New"))
    assert after["subtitle"] == "New" and _hero_id(after) == course["cover"]["id"] and len(after["final_assessment"]) == 2


def test_omitted_cover_and_assessment_are_kept(client, course):
    """Backend safeguard: a client that leaves the keys out loses nothing."""
    after = _patch(client, course["h"], course["id"], _base_payload(course["instructor"], subtitle="Partial"))
    assert _hero_id(after) == course["cover"]["id"]
    assert len(after["final_assessment"]) == 2
    assert after["final_assessment_required"] is True and after["final_assessment_passing_score"] == 80


def test_replace_and_explicitly_remove_cover(client, course):
    h, pid = course["h"], course["id"]
    other = _upload(client, h, alt="Second cover")
    assert _hero_id(_patch(client, h, pid, _editor_payload(course["instructor"], heroMediaId=other["id"]))) == other["id"]
    removed = _patch(client, h, pid, _editor_payload(course["instructor"], heroMediaId=None))
    assert removed["hero_media"] is None
    assert len(removed["final_assessment"]) == 2  # removing the cover touches nothing else


def test_explicit_assessment_removal(client, course):
    h, pid = course["h"], course["id"]
    removed = _patch(client, h, pid, _base_payload(course["instructor"], heroMediaId=course["cover"]["id"], finalAssessment=[]))
    assert removed["final_assessment"] == [] and removed["final_assessment_required"] is False
    assert _hero_id(removed) == course["cover"]["id"]
    again = _patch(client, h, pid, _editor_payload(course["instructor"], finalAssessment=None))
    assert again["final_assessment"] == []


def test_assessment_updates_persist(client, course):
    h, pid = course["h"], course["id"]
    edited = [dict(QUESTIONS[0], prompt="Edited prompt", explanation="Edited explanation")]
    after = _patch(client, h, pid, _editor_payload(course["instructor"], finalAssessment=edited, finalAssessmentPassingScore=60))
    assert after["final_assessment"][0]["prompt"] == "Edited prompt"
    assert after["final_assessment"][0]["explanation"] == "Edited explanation"
    assert after["final_assessment_passing_score"] == 60
    assert _admin(client, h, pid)["final_assessment"] == after["final_assessment"]


@pytest.mark.parametrize("sequence", [("published", "draft"), ("published", "archived"), ("archived", "draft")])
def test_status_changes_keep_cover_and_assessment(client, course, sequence):
    h, pid = course["h"], course["id"]
    for status in sequence:
        data = _patch(client, h, pid, _editor_payload(course["instructor"], heroMediaId=course["cover"]["id"], status=status))
        assert data["status"] == status
        assert _hero_id(data) == course["cover"]["id"] and len(data["final_assessment"]) == 2


def test_published_cover_reaches_public_detail_and_catalogue(client, course):
    data = _patch(client, course["h"], course["id"], _editor_payload(course["instructor"], heroMediaId=course["cover"]["id"], status="published"))
    public = client.get(f"/api/v1/learning/{data['slug']}").get_json()["data"]
    assert public["hero_media"]["id"] == course["cover"]["id"] and public["hero_media"]["alt_text"] == "Cover alt"
    card = next(i for i in client.get("/api/v1/learning").get_json()["data"] if i["slug"] == data["slug"])
    assert card["hero_media"]["id"] == course["cover"]["id"]


def test_invalid_media_ids_are_clean_404s(client, course):
    h = course["h"]
    res = client.post("/api/v1/learning/admin/programs", json=_base_payload(course["instructor"], heroMediaId=999999), headers=h)
    assert res.status_code == 404
    assert "heroMediaId" in res.get_json()["error"]["details"]
    res = client.patch(f"/api/v1/learning/admin/programs/{course['id']}", json=_base_payload(course["instructor"], heroMediaId=999999), headers=h)
    assert res.status_code == 404
    assert _hero_id(_admin(client, h, course["id"])) == course["cover"]["id"]  # nothing changed
    res = client.post("/api/v1/learning-paths/admin", json={"title": "P", "heroMediaId": 999999}, headers=h)
    assert res.status_code == 404
    res = client.put(f"/api/v1/learning/admin/programs/{course['id']}/curriculum", headers=h, json={"modules": [{"title": "M", "lessons": [
        {"title": "V", "lessonType": "video", "externalUrl": "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "thumbnailMediaId": 999999}]}]})
    assert res.status_code == 404


# --- learning paths, lesson thumbnails and embedded images --------------------


def test_learning_path_image_persistence(client, course):
    h = course["h"]
    image = _upload(client, h, alt="Path alt", caption="Path caption", credit=LONG_CREDIT)
    created = client.post("/api/v1/learning-paths/admin", json={"title": "Path", "heroMediaId": image["id"], "programIds": [course["id"]]}, headers=h)
    assert created.status_code == 201
    path_id = created.get_json()["data"]["id"]
    updated = client.put(f"/api/v1/learning-paths/admin/{path_id}", json={"title": "Path renamed", "heroMediaId": image["id"], "programIds": [course["id"]]}, headers=h)
    assert updated.get_json()["data"]["heroMedia"]["id"] == image["id"]
    kept = client.put(f"/api/v1/learning-paths/admin/{path_id}", json={"title": "Path again", "programIds": [course["id"]]}, headers=h)
    assert kept.get_json()["data"]["heroMedia"]["id"] == image["id"]  # omitted = kept
    hero = client.get(f"/api/v1/learning-paths/admin/{path_id}", headers=h).get_json()["data"]["heroMedia"]
    assert hero["credit"] == LONG_CREDIT and hero["caption"] == "Path caption" and hero["alt_text"] == "Path alt"
    removed = client.put(f"/api/v1/learning-paths/admin/{path_id}", json={"title": "Path", "heroMediaId": None, "programIds": [course["id"]]}, headers=h)
    assert removed.get_json()["data"]["heroMedia"] is None


def _image_block(media, alt="Figure alt"):
    return {"type": "image", "media": {"id": media["id"], "mediaPath": media["public_url"]}, "alt": alt,
            "caption": "Figure caption", "credit": LONG_CREDIT, "decorative": False}


def test_lesson_thumbnail_and_embedded_image_persistence(client, course):
    h, pid = course["h"], course["id"]
    thumb, figure = _upload(client, h, alt="Thumb alt"), _upload(client, h)
    url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    first = client.put(f"/api/v1/learning/admin/programs/{pid}/curriculum", headers=h, json={"modules": [{"title": "M", "lessons": [
        {"title": "Video", "lessonType": "video", "externalUrl": url, "thumbnailMediaId": thumb["id"]},
        {"title": "Text", "lessonType": "text", "content": [{"type": "paragraph", "text": "Body"}, _image_block(figure)]}]}]}).get_json()["data"]
    module = first["modules"][0]
    video, text = module["lessons"]
    assert video["thumbnail"]["id"] == thumb["id"] and video["thumbnail"]["alt_text"] == "Thumb alt"
    block = text["content"][1]
    assert block["media"]["id"] == figure["id"] and block["alt"] == "Figure alt" and block["credit"] == LONG_CREDIT

    # A re-save that omits the thumbnail keeps it; ids (and so progress) are stable.
    second = client.put(f"/api/v1/learning/admin/programs/{pid}/curriculum", headers=h, json={"modules": [{"id": module["id"], "title": "M", "lessons": [
        {"id": video["id"], "title": "Video", "lessonType": "video", "externalUrl": url},
        {"id": text["id"], "title": "Text", "lessonType": "text", "content": text["content"]}]}]}).get_json()["data"]
    lessons = second["modules"][0]["lessons"]
    assert [l["id"] for l in lessons] == [video["id"], text["id"]]
    assert lessons[0]["thumbnail"]["id"] == thumb["id"]
    assert lessons[1]["content"][1]["media"]["id"] == figure["id"]
    # Explicit null removes it.
    third = client.put(f"/api/v1/learning/admin/programs/{pid}/curriculum", headers=h, json={"modules": [{"id": module["id"], "title": "M", "lessons": [
        {"id": video["id"], "title": "Video", "lessonType": "video", "externalUrl": url, "thumbnailMediaId": None}]}]}).get_json()["data"]
    assert third["modules"][0]["lessons"][0]["thumbnail"] is None


def test_course_save_keeps_curriculum_and_learner_progress(client, app, course):
    from app.extensions import db
    from app.models.learning_enrollment import LearningEnrollment, LearningLessonProgress
    from app.models.user import User

    h, pid = course["h"], course["id"]
    curriculum = client.put(f"/api/v1/learning/admin/programs/{pid}/curriculum", headers=h, json={"modules": [{"title": "M", "lessons": [
        {"title": "Text", "lessonType": "text", "content": [{"type": "paragraph", "text": "Body"}]}]}]}).get_json()["data"]
    lesson_id = curriculum["modules"][0]["lessons"][0]["id"]
    with app.app_context():
        user = User.query.filter_by(email="learning-editor@example.com").first()
        enrollment = LearningEnrollment(learning_program_id=pid, user_id=user.id, status="active", final_assessment_best_score=90)
        db.session.add(enrollment)
        db.session.flush()
        db.session.add(LearningLessonProgress(enrollment_id=enrollment.id, lesson_id=lesson_id))
        db.session.commit()
        enrollment_id = enrollment.id
    _patch(client, h, pid, _editor_payload(course["instructor"], heroMediaId=course["cover"]["id"], status="published"))
    _patch(client, h, pid, _editor_payload(course["instructor"], heroMediaId=course["cover"]["id"], subtitle="x"))
    with app.app_context():
        enrollment = db.session.get(LearningEnrollment, enrollment_id)
        assert enrollment.final_assessment_best_score == 90
        assert LearningLessonProgress.query.filter_by(enrollment_id=enrollment_id, lesson_id=lesson_id).count() == 1
    assert _admin(client, h, pid)["modules"][0]["lessons"][0]["id"] == lesson_id


# --- Media Library delete protection -----------------------------------------


def _delete(client, h, media_id):
    return client.delete(f"/api/v1/media/{media_id}", headers=h)


def _assert_blocked(client, app, h, media, where):
    paths = _files(app, media["id"])
    res = _delete(client, h, media["id"])
    assert res.status_code == 409, res.get_json()
    error = res.get_json()["error"]
    assert error["code"] == "media_in_use"
    assert where in error["message"], error["message"]
    assert all(os.path.exists(p) for p in paths)  # original + every variant intact
    assert client.get(f"/api/v1/media/{media['id']}", headers=h).status_code == 200
    return error


def test_course_cover_delete_is_blocked_and_files_survive(client, app, course):
    error = _assert_blocked(client, app, course["h"], course["cover"], "Course “Women in Leadership Foundations” (cover/hero image)")
    assert error["details"]["usages"]


def test_path_and_thumbnail_and_block_images_are_protected(client, app, course):
    h, pid = course["h"], course["id"]
    path_image, thumb, lesson_image, overview_image, og = (_upload(client, h) for _ in range(5))
    client.post("/api/v1/learning-paths/admin", json={"title": "Leadership path", "heroMediaId": path_image["id"]}, headers=h)
    client.put(f"/api/v1/learning/admin/programs/{pid}/curriculum", headers=h, json={"modules": [{"title": "M", "lessons": [
        {"title": "Video lesson", "lessonType": "video", "externalUrl": "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "thumbnailMediaId": thumb["id"]},
        {"title": "Text lesson", "lessonType": "text", "content": [_image_block(lesson_image)]}]}]})
    _patch(client, h, pid, _editor_payload(course["instructor"], heroMediaId=course["cover"]["id"],
                                           overview=[_image_block(overview_image)], seo={"ogImageMediaId": og["id"]}))
    _assert_blocked(client, app, h, path_image, "Learning path “Leadership path”")
    _assert_blocked(client, app, h, thumb, "Lesson “Video lesson” (video thumbnail)")
    _assert_blocked(client, app, h, lesson_image, "Lesson “Text lesson” (an image in the content)")
    _assert_blocked(client, app, h, overview_image, "(an image in the overview)")
    _assert_blocked(client, app, h, og, "(the social sharing image)")


def test_article_and_event_media_stay_protected(client, app, course):
    from app.extensions import db
    from app.models.article import Article
    from app.models.opportunity import Event
    from app.models.people import Author

    h = course["h"]
    hero, body, cover = (_upload(client, h) for _ in range(3))
    with app.app_context():
        author = Author.query.first()
        db.session.add(Article(slug="protected-article", title="Protected article", author_id=author.id, status="draft",
                               hero_media_id=hero["id"], content=[{"type": "paragraph", "text": "x"}, _image_block(body)]))
        db.session.add(Event(slug="protected-event", title="Protected event", date=date(2027, 1, 1), cover_media_id=cover["id"]))
        db.session.commit()
    _assert_blocked(client, app, h, hero, "Article “Protected article” (cover/hero image)")
    _assert_blocked(client, app, h, body, "Article “Protected article” (an image in the content)")
    _assert_blocked(client, app, h, cover, "Event “Protected event” (cover image)")


def test_unused_media_is_deleted_with_its_files(client, app, course):
    unused = _upload(client, course["h"])
    paths = _files(app, unused["id"])
    assert _delete(client, course["h"], unused["id"]).status_code == 200
    assert not any(os.path.exists(p) for p in paths)
    assert client.get(f"/api/v1/media/{unused['id']}", headers=course["h"]).status_code == 404


def test_database_failure_during_delete_keeps_record_and_files(client, app, course, monkeypatch):
    from app.extensions import db

    unused = _upload(client, course["h"])
    paths = _files(app, unused["id"])

    def failing_commit():
        raise RuntimeError("database went away")

    monkeypatch.setattr(db.session, "commit", failing_commit)
    with pytest.raises(RuntimeError):
        with app.test_request_context():
            from app.models.media import Media
            from app.services.media import MediaService

            MediaService(app).delete(db.session.get(Media, unused["id"]))
    monkeypatch.undo()
    db.session.rollback()
    assert all(os.path.exists(p) for p in paths)
    assert client.get(f"/api/v1/media/{unused['id']}", headers=course["h"]).status_code == 200


def test_file_cleanup_failure_is_logged_and_recoverable(client, app, course, monkeypatch, caplog):
    unused = _upload(client, course["h"])
    paths = _files(app, unused["id"])
    real_remove = os.remove

    def flaky_remove(path):
        if path == paths[0]:
            raise PermissionError("read-only")
        real_remove(path)

    monkeypatch.setattr(os, "remove", flaky_remove)
    assert _delete(client, course["h"], unused["id"]).status_code == 200
    monkeypatch.undo()
    assert os.path.exists(paths[0]) and "could not be removed" in caplog.text
    with app.app_context():
        from app.services.media import MediaService

        orphans = MediaService(app).find_orphan_files(min_age_seconds=0)
    assert os.path.realpath(paths[0]) in orphans
    assert not any(os.path.realpath(p) in orphans for p in _files(app, course["cover"]["id"]))  # in-use files never listed


# --- metadata rendering ---------------------------------------------------------


def test_first_paint_learning_card_uses_stored_alt_text():
    from app.services.first_paint import learning_card

    media = {"id": 1, "public_url": "/media/originals/a.jpg", "alt_text": "Two women at a whiteboard", "variants": {}}
    assert 'alt="Two women at a whiteboard"' in learning_card({"slug": "c", "title": "Course", "hero_media": media})
    assert 'alt="Course"' in learning_card({"slug": "c", "title": "Course", "hero_media": dict(media, alt_text="")})


def test_prerendered_image_caption_wraps_long_credits():
    from app.services.prerender import _FIGCAPTION_CLASS

    assert "[overflow-wrap:anywhere]" in _FIGCAPTION_CLASS


# --- read-only recovery diagnostic ---------------------------------------------


def test_learning_media_audit_is_read_only_and_finds_candidates(client, app, course):
    from app.extensions import db
    from app.models.learning import LearningProgram
    from app.models.media import Media
    from app.services.learning_media_audit import run_learning_media_audit

    h, pid = course["h"], course["id"]
    # The pre-fix editor bug's footprint: saved in the editor, cover and questions gone.
    _patch(client, h, pid, _base_payload(course["instructor"], heroMediaId=None, finalAssessment=[]))
    missing = _upload(client, h)
    client.put(f"/api/v1/learning/admin/programs/{pid}/curriculum", headers=h, json={"modules": [{"title": "M", "lessons": [
        {"title": "Broken figure", "lessonType": "text", "content": [{"type": "paragraph", "text": "x"}, _image_block(missing)]}]}]})
    for path in _files(app, missing["id"]):
        os.remove(path)
    with app.app_context():
        before = (LearningProgram.query.count(), Media.query.count())
        report = run_learning_media_audit()
        db.session.rollback()
        assert (LearningProgram.query.count(), Media.query.count()) == before
        assert not db.session.dirty and not db.session.new
    course_row = next(r for r in report["coursesWithoutCover"] if r["id"] == pid)
    assert course_row["editorSaves"] >= 1 and "may have been cleared" in course_row["evidence"]
    assert any(r["id"] == pid for r in report["coursesWithEmptyAssessmentAndEvidence"])
    assert any(r["id"] == missing["id"] for r in report["mediaWithMissingFiles"])
    assert any(r["title"] == "Broken figure" and r["mediaId"] == missing["id"] for r in report["brokenEmbeddedImages"])
