"""Learning expansion Phase 5: audio blocks, protected audio streaming and
format inference that counts media blocks."""
import io
from unittest.mock import patch

from tests.conftest import auth_headers
from tests.test_course_purchases import EMAIL, _course as _product_course
from tests.test_guest_checkout import _enable, _init, _member, _success, protected_root, sent  # noqa: F401
from tests.test_learning_cms import _base_payload, editor_token, instructor_slug  # noqa: F401
from tests.test_learning_enrollments import _make_program
from tests.test_learning_expansion_phase4 import _enroll

# A minimal but genuine MP3: empty ID3v2.3 tag, then an MPEG-1 Layer III frame header.
MP3 = b"ID3\x03\x00\x00\x00\x00\x00\x00" + b"\xff\xfb\x90\x64" + bytes(range(256)) * 4
M4A = b"\x00\x00\x00\x20ftypM4A \x00\x00\x00\x00M4A mp42isom" + b"\x00" * 64
MP4_VIDEO = b"\x00\x00\x00\x20ftypisom\x00\x00\x02\x00isomiso2avc1mp41" + b"\x00" * 64


def _upload(client, h, program_id, data=MP3, name="Episode.mp3", mime="audio/mpeg", title="Episode"):
    return client.post("/api/v1/learning/admin/materials/upload", headers=h, content_type="multipart/form-data",
                       data={"programId": str(program_id), "title": title, "file": (io.BytesIO(data), name, mime)})


def _set_content(lesson_id, content, preview=False):
    from app.extensions import db
    from app.models.learning import LearningLesson

    db.session.expire_all()
    lesson = db.session.get(LearningLesson, lesson_id)
    lesson.content = content
    lesson.is_preview = preview
    db.session.commit()


def _audio(mid, **kw):
    return {"type": "audio", "id": "a1", "title": "Episode 1", "source": "upload", "materialId": mid, "allowDownload": False,
            "public": False, "transcript": "Hello & welcome", **kw}


def _stream(client, lesson_id, mid, headers=None, purpose="stream"):
    return client.post(f"/api/v1/learning/lessons/{lesson_id}/materials/{mid}/access", headers=headers or {}, json={"purpose": purpose})


def test_audio_upload_checks_real_content_type_and_size(client, app, editor_token, protected_root):  # noqa: F811
    h = auth_headers(editor_token)
    program_id, _ = _make_program(app)
    mp3 = _upload(client, h, program_id)
    assert mp3.status_code == 201, mp3.get_json()
    assert mp3.get_json()["data"]["fileFormat"] == "MP3" and mp3.get_json()["data"]["isAudio"] is True
    assert _upload(client, h, program_id, data=M4A, name="Talk.m4a", mime="audio/mp4").status_code == 201
    assert any(p.name.startswith("learning_audio_") for p in protected_root.iterdir())
    # Name or browser type alone never decide: text renamed .mp3, a video MP4 renamed .m4a, a lying MIME.
    assert _upload(client, h, program_id, data=b"not audio at all", name="fake.mp3").status_code == 415
    assert _upload(client, h, program_id, data=MP4_VIDEO, name="video.m4a", mime="audio/mp4").status_code == 415
    assert _upload(client, h, program_id, name="x.mp3", mime="image/png").status_code == 415
    assert _upload(client, h, program_id, name="x.wav", mime="audio/wav").status_code == 415
    app.config["MAX_PROTECTED_AUDIO_UPLOAD_SIZE"] = 100
    assert _upload(client, h, program_id).status_code == 413
    assert not any(p.name.endswith(".part") for p in protected_root.iterdir())


def test_audio_blocks_validation_and_external_embeds(client, app, editor_token, instructor_slug, protected_root):  # noqa: F811
    h = auth_headers(editor_token)
    res = client.post("/api/v1/learning/admin/programs", json=_base_payload(instructor_slug, registrationRequired=False), headers=h)
    pid = res.get_json()["data"]["id"]
    pdf = client.post("/api/v1/learning/admin/materials/upload", headers=h, content_type="multipart/form-data",
                      data={"programId": str(pid), "file": (io.BytesIO(b"%PDF-1.4 x"), "x.pdf", "application/pdf")}).get_json()["data"]["id"]
    mid = _upload(client, h, pid).get_json()["data"]["id"]

    def put(blocks):
        return client.put(f"/api/v1/learning/admin/programs/{pid}/curriculum", headers=h,
                          json={"modules": [{"title": "M", "lessons": [{"title": "L", "lessonType": "text", "content": blocks}]}]})

    ext = lambda url, **kw: {"type": "audio", "source": "external", "url": url, "title": "Pod", **kw}  # noqa: E731
    ok = put([ext("https://open.spotify.com/episode/4rOoJ6Egrf8K2IrywzwOMk"),
              ext("https://soundcloud.com/wsf-team/episode-one"),
              ext("https://podcasts.apple.com/gb/podcast/wsf-talks/id1234567890?i=1000600000000"),
              ext("https://example.org/podcast/episode-1"),
              _audio(mid, id="up1", allowDownload=True), {"type": "paragraph", "text": "Notes"},
              {"type": "video", "url": "https://vimeo.com/123456789"}])
    assert ok.status_code == 200, ok.get_json()
    blocks = ok.get_json()["data"]["modules"][0]["lessons"][0]["content"]
    assert [b.get("embedUrl") for b in blocks[:4]] == [
        "https://open.spotify.com/embed/episode/4rOoJ6Egrf8K2IrywzwOMk",
        "https://w.soundcloud.com/player/?url=https%3A%2F%2Fsoundcloud.com%2Fwsf-team%2Fepisode-one&auto_play=false&visual=false",
        "https://embed.podcasts.apple.com/gb/podcast/wsf-talks/id1234567890?i=1000600000000",
        None]  # any other https host: a plain "Listen" link, never an embed
    assert [b["provider"] for b in blocks[:4]] == ["spotify", "soundcloud", "apple_podcasts", "link"]
    assert blocks[4]["material"]["title"] == "Episode" and blocks[4]["allowDownload"] is True
    assert blocks[4]["transcript"] == "Hello & welcome" and "resource_" not in str(blocks)
    for bad in [ext("http://insecure.example/ep.mp3"), ext("javascript:alert(1)"), _audio(pdf), _audio(999999)]:
        res = put([bad])
        assert res.status_code == 422, bad
    assert put([ext('<iframe src="https://evil.example"></iframe>')]).status_code == 422
    assert put([_audio(mid, id=f"a{i}") for i in range(13)]).status_code == 422
    # An audio file placed in a lesson cannot be deleted.
    assert client.delete(f"/api/v1/learning/admin/programs/{pid}/materials/{mid}", headers=h).status_code == 409


def test_protected_stream_supports_range_and_rechecks_access_every_request(client, app, editor_token, protected_root):  # noqa: F811
    h = auth_headers(editor_token)
    program_id, (lesson_id, _) = _make_program(app, registration_required=True)
    mid = _upload(client, h, program_id).get_json()["data"]["id"]
    _set_content(lesson_id, [_audio(mid)])
    assert _stream(client, lesson_id, mid).status_code == 401  # anonymous
    learner, _ = _member(client, "listener@example.invalid")
    assert _stream(client, lesson_id, mid, learner).status_code == 403  # not enrolled
    enrollment_id = _enroll(client, program_id, learner)
    res = _stream(client, lesson_id, mid, learner)
    assert res.status_code == 200 and res.get_json()["data"]["expiresInMinutes"] == 30
    url = res.get_json()["data"]["streamUrl"]
    full = client.get(url)
    assert full.status_code == 200 and full.data == MP3 and full.mimetype == "audio/mpeg"
    assert full.headers["Accept-Ranges"] == "bytes" and "no-store" in full.headers["Cache-Control"]
    assert "attachment" not in full.headers.get("Content-Disposition", "")
    part = client.get(url, headers={"Range": "bytes=10-13"})
    assert part.status_code == 206 and part.data == MP3[10:14]
    assert part.headers["Content-Range"] == f"bytes 10-13/{len(MP3)}"
    # Download is opt-in per block; stream and download tokens never swap.
    assert _stream(client, lesson_id, mid, learner, purpose="download").status_code == 404
    assert client.get(url.replace("/stream/", "/download/")).status_code == 404
    _set_content(lesson_id, [_audio(mid, allowDownload=True)])
    dl = _stream(client, lesson_id, mid, learner, purpose="download")
    assert dl.status_code == 200 and "attachment" in client.get(dl.get_json()["data"]["downloadUrl"]).headers["Content-Disposition"]
    # Withdrawing stops the retained URL on the very next (seek) request.
    assert client.post(f"/api/v1/learning-enrollments/{enrollment_id}/withdraw", headers=learner).status_code == 200
    assert client.get(url, headers={"Range": "bytes=0-3"}).status_code == 404
    assert client.get("/api/v1/learning/materials/stream/forged-token").status_code == 404


def test_stream_stops_on_refund_unpublish_and_membership_expiry(client, app, editor_token, protected_root, sent, monkeypatch):  # noqa: F811
    from app.extensions import db
    from app.models.learning import LearningLesson, LearningModule, LearningProgram
    from app.models.resource import ResourcePurchase
    from app.services.purchase_delivery import revoke_purchase

    h = auth_headers(editor_token)
    _enable(app)
    slug, program_id = _product_course(app)
    lesson_id = LearningLesson.query.join(LearningModule).filter(LearningModule.learning_program_id == program_id).first().id
    mid = _upload(client, h, program_id).get_json()["data"]["id"]
    _set_content(lesson_id, [_audio(mid)])
    buyer, _ = _member(client, EMAIL)
    with patch("app.services.resource_payments.initialize_transaction", side_effect=_init):
        reference = client.post(f"/api/v1/checkout/courses/{slug}", headers=buyer).get_json()["data"]["reference"]
    with patch("app.services.resource_payments.verify_transaction", return_value=_success(app, reference)):
        client.get(f"/api/v1/resources/payments/{reference}", headers=buyer)
    url = _stream(client, lesson_id, mid, buyer).get_json()["data"]["streamUrl"]
    assert client.get(url, headers={"Range": "bytes=0-3"}).status_code == 206
    revoke_purchase(ResourcePurchase.query.filter_by(learning_program_id=program_id).one(), status="refunded", reason="t", actor=None)
    assert client.get(url, headers={"Range": "bytes=4-7"}).status_code == 404  # mid-playback
    # Circle course: membership expiry stops playback; unpublishing stops everyone but Studio.
    circle_id, (circle_lesson, _) = _make_program(app, access_type="circle_only")
    cmid = _upload(client, h, circle_id).get_json()["data"]["id"]
    _set_content(circle_lesson, [_audio(cmid)])
    member, uid = _member(client, "circle-listener@example.invalid")
    monkeypatch.setattr("app.services.learning_access.has_circle_access", lambda user: True)
    _enroll(client, circle_id, member)
    curl = _stream(client, circle_lesson, cmid, member).get_json()["data"]["streamUrl"]
    assert client.get(curl).status_code == 200
    monkeypatch.setattr("app.services.learning_access.has_circle_access", lambda user: False)
    assert client.get(curl).status_code == 404
    monkeypatch.setattr("app.services.learning_access.has_circle_access", lambda user: True)
    db.session.expire_all()
    db.session.get(LearningProgram, circle_id).status = "draft"
    db.session.commit()
    assert client.get(curl).status_code == 404
    assert _stream(client, circle_lesson, cmid, h).status_code == 200  # Studio preview


def test_public_preview_audio_is_opt_in(client, app, editor_token, protected_root):  # noqa: F811
    h = auth_headers(editor_token)
    program_id, (lesson_id, _) = _make_program(app, access_type="circle_only")
    mid = _upload(client, h, program_id).get_json()["data"]["id"]
    _set_content(lesson_id, [_audio(mid)], preview=True)
    assert _stream(client, lesson_id, mid).status_code == 401
    _set_content(lesson_id, [_audio(mid, public=True)], preview=True)
    res = _stream(client, lesson_id, mid)
    assert res.status_code == 200 and client.get(res.get_json()["data"]["streamUrl"]).status_code == 200
    _set_content(lesson_id, [_audio(mid, public=True)], preview=False)  # no longer a preview lesson
    assert client.get(res.get_json()["data"]["streamUrl"]).status_code == 404


def test_listening_positions_are_private_and_never_complete_a_lesson(client, app, editor_token, protected_root):  # noqa: F811
    h = auth_headers(editor_token)
    program_id, (lesson_id, _) = _make_program(app, registration_required=True)
    mid = _upload(client, h, program_id).get_json()["data"]["id"]
    _set_content(lesson_id, [_audio(mid), {"type": "audio", "id": "ext", "source": "external", "url": "https://open.spotify.com/episode/4rOoJ6Egrf8K2IrywzwOMk"}])
    learner, _ = _member(client, "pos@example.invalid")
    other, _ = _member(client, "other-pos@example.invalid")
    eid = _enroll(client, program_id, learner)
    base = f"/api/v1/learning-enrollments/{eid}/lessons/{lesson_id}/media-positions"
    assert client.put(base, headers=learner, json={"blockId": "a1", "position": 95.4, "duration": 600}).status_code == 200
    assert client.put(base, headers=learner, json={"blockId": "a1", "position": 120}).status_code == 200
    assert client.get(base, headers=learner).get_json()["data"] == {"a1": 120}
    assert client.put(base, headers=learner, json={"blockId": "ext", "position": 5}).status_code == 404  # external: not tracked
    assert client.put(base, headers=learner, json={"blockId": "a1", "position": -1}).status_code == 422
    assert client.get(base, headers=other).status_code == 404
    assert client.put(base, headers=other, json={"blockId": "a1", "position": 1}).status_code == 404
    me = client.get("/api/v1/learning-enrollments/me", headers=learner).get_json()["data"]
    items = me["items"] if isinstance(me, dict) else me
    assert all(e["completed_lessons"] == 0 for e in items)
    export = client.get("/api/v1/account/export", headers=learner).get_json()
    assert '"block_id": "a1"' in str(export).replace("'", '"')


def test_format_inference_counts_media_blocks(client, app):
    from app.extensions import db
    from app.models.learning import LearningLesson, LearningModule, LearningProgram

    def course(blocks_per_lesson):
        program_id, lesson_ids = _make_program(app, lesson_count=len(blocks_per_lesson), registration_required=False)
        for lesson_id, blocks in zip(lesson_ids, blocks_per_lesson):
            _set_content(lesson_id, blocks)
        return db.session.get(LearningProgram, program_id).slug

    video = {"type": "video", "url": "https://vimeo.com/123456789", "provider": "vimeo"}
    audio = {"type": "audio", "source": "external", "url": "https://open.spotify.com/episode/4rOoJ6Egrf8K2IrywzwOMk", "provider": "spotify"}
    text = {"type": "paragraph", "text": "x"}
    cases = {
        course([[text], [text]]): ("text", "Text-based"),
        course([[video], [video, text], [video], [text]]): ("video_led", "Video-led"),
        course([[audio], [audio], [audio], [text]]): ("audio_led", "Audio-led"),
        course([[video], [audio], [text]]): ("mixed", "Mixed format"),
    }
    listing = {i["slug"]: i for i in client.get("/api/v1/learning").get_json()["data"]}
    for slug, (fmt, label) in cases.items():
        assert (listing[slug]["stats"]["format"], listing[slug]["stats"]["formatLabel"]) == (fmt, label), slug
        detail = client.get(f"/api/v1/learning/{slug}").get_json()["data"]["stats"]
        assert (detail["format"], detail["formatLabel"]) == (fmt, label), slug  # card and detail agree
        filtered = {i["slug"] for i in client.get("/api/v1/learning", query_string={"format": fmt}).get_json()["data"]}
        assert slug in filtered  # and so does the filter
        others = {f for f in ("text", "video_led", "audio_led", "mixed") if f != fmt}
        for other in others:
            assert slug not in {i["slug"] for i in client.get("/api/v1/learning", query_string={"format": other}).get_json()["data"]}
    facets = client.get("/api/v1/learning/meta/facets").get_json()["data"]["formats"]
    assert {"text", "video_led", "audio_led", "mixed"} <= set(facets)
    assert LearningModule and LearningLesson  # imported models used above
