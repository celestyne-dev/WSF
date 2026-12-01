"""Learning expansion Phase 2: descriptive primary format and blocks on every
lesson type, without losing data on repeated or partial saves."""
import io

import pytest
from PIL import Image

from tests.conftest import auth_headers
from tests.test_learning_cms import _base_payload, editor_token, instructor_slug, published_article_slug  # noqa: F401

YT = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


@pytest.fixture()
def media_root(app, tmp_path):
    app.config["MEDIA_ROOT"] = str(tmp_path)
    app.config["MEDIA_URL"] = "/media"
    return tmp_path


def _upload(client, h):
    buf = io.BytesIO()
    Image.new("RGB", (400, 300), (90, 60, 70)).save(buf, "PNG")
    res = client.post("/api/v1/media/upload", headers=h, content_type="multipart/form-data",
                      data={"file": (io.BytesIO(buf.getvalue()), "i.png", "image/png"), "alt_text": "Alt"})
    return res.get_json()["data"]


def _course(client, h, instructor, **kw):
    res = client.post("/api/v1/learning/admin/programs", json=_base_payload(instructor, registrationRequired=False, **kw), headers=h)
    assert res.status_code == 201, res.get_json()
    return res.get_json()["data"]


def _publish(client, h, instructor, pid, **kw):
    res = client.patch(f"/api/v1/learning/admin/programs/{pid}", json=_base_payload(instructor, status="published", registrationRequired=False, **kw), headers=h)
    assert res.status_code == 200, res.get_json()
    return res.get_json()["data"]


def _put(client, h, pid, lessons, module_id=None):
    res = client.put(f"/api/v1/learning/admin/programs/{pid}/curriculum", headers=h,
                     json={"modules": [{"id": module_id, "title": "M", "lessons": lessons}]})
    return res


# --- primary format ------------------------------------------------------------------


def test_existing_courses_keep_their_derived_format(client, editor_token, instructor_slug):  # noqa: F811
    h = auth_headers(editor_token)
    pid = _course(client, h, instructor_slug)["id"]  # API callers that don't send it -> NULL (automatic)
    _put(client, h, pid, [{"title": "T", "lessonType": "text", "content": [{"type": "paragraph", "text": "x"}]}])
    data = _publish(client, h, instructor_slug, pid)
    assert data["primary_format"] is None
    item = next(i for i in client.get("/api/v1/learning").get_json()["data"] if i["id"] == pid)
    assert item["stats"]["format"] == "text" and item["stats"]["formatLabel"] == "Text-based"


def test_explicit_format_labels_filters_and_contract(client, editor_token, instructor_slug):  # noqa: F811
    h = auth_headers(editor_token)
    pid = _course(client, h, instructor_slug, primaryFormat="mixed")["id"]
    _put(client, h, pid, [{"title": "T", "lessonType": "text", "content": [{"type": "paragraph", "text": "x"}]}])
    data = _publish(client, h, instructor_slug, pid, primaryFormat="mixed")
    assert data["primary_format"] == "mixed" and data["stats"]["formatLabel"] == "Mixed media"
    # Filtered by the explicit choice, not the (text-only) lessons.
    ids = lambda fmt: {i["id"] for i in client.get("/api/v1/learning", query_string={"format": fmt}).get_json()["data"]}
    assert pid in ids("mixed") and pid not in ids("text")
    # Omitted = keep; explicit null = automatic.
    assert _publish(client, h, instructor_slug, pid)["primary_format"] == "mixed"
    video = _publish(client, h, instructor_slug, pid, primaryFormat="video")
    assert video["stats"]["formatLabel"] == "Video-based" and pid in ids("video_led")
    assert _publish(client, h, instructor_slug, pid, primaryFormat=None)["primary_format"] is None
    # Phase 5 enabled audio (audio lessons now exist); unknown values are still refused.
    audio = _publish(client, h, instructor_slug, pid, primaryFormat="audio")
    assert audio["stats"]["formatLabel"] == "Audio-based" and pid in ids("audio_led")
    bad = client.patch(f"/api/v1/learning/admin/programs/{pid}", json=_base_payload(instructor_slug, primaryFormat="podcast"), headers=h)
    assert bad.status_code == 422


# --- blocks on every lesson type -----------------------------------------------------


def test_video_lesson_carries_blocks_and_repeated_saves_keep_everything(client, app, editor_token, instructor_slug, published_article_slug, media_root):  # noqa: F811
    h = auth_headers(editor_token)
    image, thumb = _upload(client, h), _upload(client, h)
    pid = _course(client, h, instructor_slug, primaryFormat="mixed", heroMediaId=image["id"],
                  finalAssessment=[{"id": "q1", "prompt": "P?", "kind": "true_false", "options": [{"id": "true", "correct": True}]}])["id"]
    blocks = [
        {"type": "paragraph", "text": "Notes under the video."},
        {"type": "image", "media": {"id": image["id"], "mediaPath": image["public_url"]}, "alt": "Diagram", "caption": "C", "credit": "Cr"},
        {"type": "summary", "title": "", "text": "In short: <strong>listen</strong>."},
        {"type": "articleLink", "articleSlug": published_article_slug, "label": "Read more", "note": "Context"},
        {"type": "knowledgeCheck", "title": "Check", "questions": [
            {"id": "k1", "prompt": "Pick B", "kind": "single", "options": [{"id": "a", "text": "A"}, {"id": "b", "text": "B", "correct": True}]}]},
    ]
    first = _put(client, h, pid, [{"title": "Video", "lessonType": "video", "externalUrl": YT, "transcript": "Full transcript",
                                   "thumbnailMediaId": thumb["id"], "content": blocks}])
    assert first.status_code == 200, first.get_json()
    module = first.get_json()["data"]["modules"][0]
    lesson = module["lessons"][0]
    assert [b["type"] for b in lesson["content"]] == ["paragraph", "image", "summary", "articleLink", "knowledgeCheck"]
    # Save the course and the curriculum again, unchanged, several times.
    for _ in range(2):
        _publish(client, h, instructor_slug, pid, primaryFormat="mixed", heroMediaId=image["id"],
                 finalAssessment=[{"id": "q1", "prompt": "P?", "kind": "true_false", "options": [{"id": "true", "correct": True}]}])
        again = _put(client, h, pid, [{"id": lesson["id"], "title": "Video", "lessonType": "video", "externalUrl": YT,
                                       "transcript": "Full transcript", "thumbnailMediaId": thumb["id"], "content": lesson["content"]}],
                     module_id=module["id"])
        assert again.status_code == 200
    data = client.get(f"/api/v1/learning/admin/programs/{pid}", headers=h).get_json()["data"]
    saved = data["modules"][0]["lessons"][0]
    assert saved["id"] == lesson["id"] and saved["transcript"] == "Full transcript"
    assert saved["thumbnail"]["id"] == thumb["id"]
    assert saved["content"] == lesson["content"]  # every block, field for field
    assert data["hero_media"]["id"] == image["id"] and len(data["final_assessment"]) == 1
    # The image used in a block and the thumbnail stay protected from deletion.
    assert client.delete(f"/api/v1/media/{thumb['id']}", headers=h).status_code == 409
    # Public payload: knowledge-check answers still stripped in the new lesson shape.
    public = client.get(f"/api/v1/learning/{data['slug']}").get_json()["data"]
    assert "correct" not in str(public["modules"][0]["lessons"][0]["content"])


def test_omitted_content_keeps_blocks_and_explicit_empty_clears(client, editor_token, instructor_slug):  # noqa: F811
    h = auth_headers(editor_token)
    pid = _course(client, h, instructor_slug)["id"]
    lesson = _put(client, h, pid, [{"title": "T", "lessonType": "text", "content": [{"type": "paragraph", "text": "Keep me"}]}]).get_json()["data"]["modules"][0]
    lid, mid = lesson["lessons"][0]["id"], lesson["id"]
    kept = _put(client, h, pid, [{"id": lid, "title": "T renamed", "lessonType": "text"}], module_id=mid).get_json()["data"]
    assert kept["modules"][0]["lessons"][0]["content"] == [{"type": "paragraph", "text": "Keep me"}]
    cleared = _put(client, h, pid, [{"id": lid, "title": "T", "lessonType": "text", "content": []}], module_id=mid).get_json()["data"]
    assert cleared["modules"][0]["lessons"][0]["content"] == []


def test_article_link_must_point_at_an_existing_article(client, editor_token, instructor_slug):  # noqa: F811
    h = auth_headers(editor_token)
    pid = _course(client, h, instructor_slug)["id"]
    res = _put(client, h, pid, [{"title": "T", "lessonType": "text", "content": [{"type": "articleLink", "articleSlug": "no-such-article"}]}])
    assert res.status_code == 422 and "Article link" in res.get_json()["error"]["message"]


def test_new_blocks_are_sanitised(app):
    from app.services.content_blocks import sanitize_content_blocks

    out = sanitize_content_blocks([
        {"type": "summary", "title": "<b>T</b>", "text": "<script>x</script>ok <em>fine</em>"},
        {"type": "articleLink", "articleSlug": "../etc/passwd", "label": "L"},
    ])
    assert "<script>" not in out[0]["text"] and "<em>fine</em>" in out[0]["text"] and out[0]["title"] == "T"
    assert out[1]["articleSlug"] == ""
