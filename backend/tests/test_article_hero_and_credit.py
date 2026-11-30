"""Article hero/credit corrections: long professional credits (422 above the
limit, never a 500 or truncation), media/article limits aligned, new
articles created without SQLAlchemy session warnings, and the hero layout
shared by the server first paint and the frontend."""
import io
import re
import warnings
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from PIL import Image
from sqlalchemy.exc import SAWarning

from app.extensions import db
from app.models.article import Article
from app.models.taxonomy import Tag, Topic
from tests.conftest import auth_headers
from tests.test_article_people_relationships import _editor_payload, _person
from tests.test_article_workflow import author_slug, editor_token  # noqa: F401

LONG_CREDIT = ("Photograph by Harvey B. Lindsley, c. 1871–1876. Library of Congress Prints and Photographs Division, "
               "Washington, D.C., LC-DIG-ppmsca-02909. Public domain. Source: https://www.loc.gov/pictures/item/"
               "2003674596/ ")


def _create(client, h, author, **extra):
    return client.post("/api/v1/articles", json=_editor_payload(author, [], **extra), headers=h)


@pytest.mark.parametrize("length,status", [(200, 201), (201, 201), (1999, 201), (2000, 201), (2001, 422)])
def test_credit_boundaries(client, editor_token, author_slug, length, status):  # noqa: F811
    h = auth_headers(editor_token)
    credit = (LONG_CREDIT * 20)[:length]
    res = _create(client, h, author_slug, title=f"Credit {length}", heroImageCredit=credit)
    assert res.status_code == status, res.get_json()
    if status == 201:
        assert res.get_json()["data"]["hero_image_credit"] == credit  # stored exactly, never truncated
    else:
        details = res.get_json()["error"]["details"]
        assert "heroImageCredit" in details and "2000" in details["heroImageCredit"][0]


def test_caption_limit_matches_the_media_caption(client, editor_token, author_slug):  # noqa: F811
    h = auth_headers(editor_token)
    assert _create(client, h, author_slug, title="Cap ok", heroImageCaption="c" * 500).status_code == 201
    bad = _create(client, h, author_slug, title="Cap long", heroImageCaption="c" * 501)
    assert bad.status_code == 422 and "heroImageCaption" in bad.get_json()["error"]["details"]


def test_media_credit_accepts_full_attributions_and_validates(client, app, editor_token, tmp_path):  # noqa: F811
    app.config["MEDIA_ROOT"] = str(tmp_path)
    h = auth_headers(editor_token)
    buf = io.BytesIO()
    Image.new("RGB", (40, 60), (90, 60, 70)).save(buf, "PNG")

    def upload(credit):
        return client.post("/api/v1/media/upload", headers=h, content_type="multipart/form-data",
                           data={"file": (io.BytesIO(buf.getvalue()), "p.png", "image/png"), "credit": credit})
    ok = upload("x" * 2000)
    assert ok.status_code == 201 and len(ok.get_json()["data"]["credit"]) == 2000
    assert upload("x" * 2001).status_code == 422
    media_id = ok.get_json()["data"]["id"]
    assert client.patch(f"/api/v1/media/{media_id}", json={"credit": "y" * 2001}, headers=h).status_code == 422
    assert client.patch(f"/api/v1/media/{media_id}", json={"caption": "y" * 501}, headers=h).status_code == 422
    assert client.patch(f"/api/v1/media/{media_id}", json={"credit": LONG_CREDIT}, headers=h).status_code == 200


def test_new_article_with_people_topics_tags_experts_and_history_saves_without_session_warnings(
        client, app, editor_token, author_slug):  # noqa: F811
    h = auth_headers(editor_token)
    harriet = _person(client, h, "Harriet Tubman")
    reviewer = _person(client, h, "Ada Reviewer")
    with app.app_context():
        db.session.add_all([Topic(slug="history-topic", name="History", status="published"),
                            Tag(slug="freedom", name="Freedom", status="published")])
        db.session.commit()
    payload = _editor_payload(author_slug, [harriet], title="Harriet Tubman biography", topicSlugs=["history-topic"],
                              tagSlugs=["freedom"], experts=[{"role": "reviewed_by", "personSlug": reviewer}],
                              heroImageCredit=LONG_CREDIT, historySection=True, historyPeriodSlugs=["19th-century"])
    with warnings.catch_warnings():
        warnings.simplefilter("error", SAWarning)  # the reported "not in session" warnings now fail the test
        res = client.post("/api/v1/articles", json=payload, headers=h)
    assert res.status_code == 201, res.get_json()
    slug = res.get_json()["data"]["slug"]
    with app.app_context():
        a = Article.query.filter_by(slug=slug).one()
        assert [p.slug for p in a.related_people] == [harriet]
        assert [t.slug for t in a.topics] == ["history-topic"] and [t.slug for t in a.tags] == ["freedom"]
        assert [e.role for e in a.experts] == ["reviewed_by"]
        assert a.history_section is True and a.history_period_slugs == ["19th-century"]
        assert a.hero_image_credit == LONG_CREDIT


def test_draft_schedule_and_publish_keep_the_long_credit(client, app, editor_token, author_slug):  # noqa: F811
    h = auth_headers(editor_token)
    slug = _create(client, h, author_slug, title="Scheduled story", heroImageCredit=LONG_CREDIT).get_json()["data"]["slug"]
    for step in ("submit-review", "approve"):
        assert client.post(f"/api/v1/articles/{slug}/{step}", headers=h).status_code == 200
    when = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    assert client.post(f"/api/v1/articles/{slug}/schedule", json={"scheduledAt": when}, headers=h).status_code == 200
    assert client.post(f"/api/v1/articles/{slug}/unschedule", headers=h).status_code == 200
    assert client.post(f"/api/v1/articles/{slug}/publish", headers=h).status_code == 200
    with app.app_context():
        a = Article.query.filter_by(slug=slug).one()
        assert a.status == "published" and a.hero_image_credit == LONG_CREDIT


def test_server_first_paint_and_frontend_use_the_same_hero_layout():
    from app.services import first_paint

    js = (Path(__file__).resolve().parents[2] / "frontend/src/utils/editorialHero.js").read_text()
    for name in ("HERO_WIDTH_CLASS", "HERO_FIGURE_CLASS", "HERO_FRAME_CLASS", "HERO_IMAGE_BASE_CLASS", "HERO_CAPTION_CLASS"):
        frontend = re.search(rf"export const {name} = '([^']+)'", js).group(1)
        assert getattr(first_paint, name) == frontend, name
    for orientation, classes in first_paint.HERO_ORIENTATION_CLASSES.items():
        assert re.search(rf"{orientation}: '([^']+)'", js).group(1) == classes, orientation
    for name in ("HERO_SQUARE_MIN", "HERO_SQUARE_MAX"):
        assert float(re.search(rf"export const {name} = ([0-9.]+)", js).group(1)) == getattr(first_paint, name)
    assert first_paint.hero_orientation(2 / 3) == "portrait" and first_paint.hero_orientation(1) == "square"
    assert first_paint.hero_orientation(16 / 9) == "landscape" and first_paint.hero_orientation(None) == "landscape"
    assert "lg:max-h-[640px]" in first_paint.hero_image_class(0.6)
    assert "object-cover" not in first_paint.hero_image_class(0.6)  # never cropped


def test_heading_ids_are_unique_and_repeats_are_kept():
    from app.services.first_paint import _toc_entries, article_heading_ids

    blocks = [{"type": "heading", "level": 2, "text": t} for t in ("Early life", "Early life", "Early life 2")]
    blocks.append({"type": "heading", "level": 3, "text": "Early Life!"})
    ids = list(article_heading_ids(blocks).values())
    assert ids == ["early-life", "early-life-2", "early-life-2-2", "early-life-3"]  # same as headingToc.js
    assert len(_toc_entries(blocks)) == 4 and len(set(ids)) == 4


def test_first_paint_article_uses_the_orientation_class(app):
    from app.services import first_paint

    portrait = {"variants": {"hero": {"width": 900, "height": 1350, "url": "/media/p.webp"}}}
    landscape = {"variants": {"hero": {"width": 1600, "height": 900, "url": "/media/l.webp"}}}
    assert first_paint.hero_orientation(first_paint._hero_aspect(portrait)) == "portrait"
    assert first_paint.hero_orientation(first_paint._hero_aspect(landscape)) == "landscape"
