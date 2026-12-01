"""Learning expansion Phase 3: several validated video blocks per lesson."""
from tests.conftest import auth_headers
from tests.test_learning_cms import _base_payload, editor_token, instructor_slug  # noqa: F401
from tests.test_learning_expansion_phase2 import _course, _publish, _put, _upload, media_root  # noqa: F401

VIDEOS = [
    ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "youtube", "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ"),
    ("https://vimeo.com/123456789", "vimeo", "https://player.vimeo.com/video/123456789"),
    ("https://fast.wistia.com/medias/abc123xyz", "wistia", "https://fast.wistia.net/embed/iframe/abc123xyz"),
    ("https://www.loom.com/share/0123456789abcdef", "loom", "https://www.loom.com/embed/0123456789abcdef"),
]


def _video(url, **kw):
    return {"type": "video", "title": "Part", "url": url, "notes": "<p>Watch for <strong>this</strong>.</p>",
            "durationMinutes": 7, "transcript": "Q&A transcript", "captionsUrl": "https://example.com/c.vtt", **kw}


def test_lesson_with_several_videos_and_written_notes(client, editor_token, instructor_slug, media_root):  # noqa: F811
    h = auth_headers(editor_token)
    thumb = _upload(client, h)
    pid = _course(client, h, instructor_slug, primaryFormat="mixed")["id"]
    blocks = [{"type": "paragraph", "text": "Intro notes."}]
    blocks += [_video(url, provider="other" if i == 0 else None, media={"id": thumb["id"], "mediaPath": thumb["public_url"]} if i == 1 else None)
               for i, (url, _, _) in enumerate(VIDEOS)]
    res = _put(client, h, pid, [{"title": "Many videos", "lessonType": "text", "isPreview": True, "content": blocks}])
    assert res.status_code == 200, res.get_json()
    module = res.get_json()["data"]["modules"][0]
    saved = module["lessons"][0]["content"]
    assert [b["type"] for b in saved] == ["paragraph", "video", "video", "video", "video"]
    for block, (url, provider, embed) in zip(saved[1:], VIDEOS):
        # Provider re-detected from the host (a contradicting label is ignored); embed derived, never stored.
        assert block["provider"] == provider and block["url"] == url and block["embedUrl"] == embed
        assert block["transcript"] == "Q&A transcript" and block["durationMinutes"] == 7
    assert len({b["id"] for b in saved[1:]}) == 4
    assert saved[2]["media"]["id"] == thumb["id"]
    # Thumbnail used by a video block is protected from deletion.
    assert client.delete(f"/api/v1/media/{thumb['id']}", headers=h).status_code == 409
    # embedUrl is not persisted.
    from app.models.learning import LearningLesson
    stored = LearningLesson.query.get(module["lessons"][0]["id"]).content
    assert all("embedUrl" not in b for b in stored)
    # Re-saving the returned blocks (embedUrl included) keeps ids and content.
    again = _put(client, h, pid, [{"id": module["lessons"][0]["id"], "title": "Many videos", "lessonType": "text", "content": saved}],
                 module_id=module["id"]).get_json()["data"]["modules"][0]["lessons"][0]["content"]
    assert again == saved
    # Learners (preview lesson, anonymous) get the same videos.
    data = _publish(client, h, instructor_slug, pid, primaryFormat="mixed")
    public = client.get(f"/api/v1/learning/{data['slug']}").get_json()["data"]["modules"][0]["lessons"][0]["content"]
    assert [b.get("embedUrl") for b in public if b["type"] == "video"] == [v[2] for v in VIDEOS]


def test_video_blocks_refuse_unsafe_or_unsupported_links(client, editor_token, instructor_slug):  # noqa: F811
    h = auth_headers(editor_token)
    pid = _course(client, h, instructor_slug)["id"]
    for url in ["https://example.com/video.mp4", "javascript:alert(1)", '<iframe src="https://evil.example"></iframe>', ""]:
        res = _put(client, h, pid, [{"title": "T", "lessonType": "text", "content": [_video(url)]}])
        assert res.status_code == 422, url
        message = res.get_json()["error"]["message"]
        # Embed code is stopped by the shared script/embed guard first.
        assert ("YouTube, Vimeo, Wistia or Loom" in message) or ("embedded element" in message and "iframe" in url)
    too_many = [_video(VIDEOS[0][0]) for _ in range(13)]
    assert _put(client, h, pid, [{"title": "T", "lessonType": "text", "content": too_many}]).status_code == 422


def test_video_block_sanitiser(app):
    from app.services.content_blocks import sanitize_content_blocks, with_video_embeds

    out = sanitize_content_blocks([_video(VIDEOS[0][0], notes='<p onclick="x()">ok<script>bad()</script></p>',
                                          captionsUrl="javascript:alert(1)", durationMinutes="9999", embedUrl="https://evil.example/",
                                          html='<iframe src="https://evil.example">', media={"id": True})])[0]
    assert "onclick" not in out["notes"] and "<script>" not in out["notes"]
    assert out["captionsUrl"] == "" and out["durationMinutes"] is None
    assert "embedUrl" not in out and "html" not in out and "media" not in out
    assert with_video_embeds([out])[0]["embedUrl"] == VIDEOS[0][2]
    # A lesson without video blocks is returned untouched.
    assert with_video_embeds([{"type": "paragraph", "text": "x"}]) == [{"type": "paragraph", "text": "x"}]
