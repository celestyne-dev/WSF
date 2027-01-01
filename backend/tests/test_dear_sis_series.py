"""Dear Sis, editorial series: the draft-preparation command, topic reuse
without duplication, draft visibility, poster placeholders blocking
publication (direct, scheduled and automatic), the series archive topics
facet, empty-archive SEO and the homepage Series section's featured picks.
"""
import os
from datetime import datetime, timedelta, timezone

import pytest

from app.extensions import db
from tests.conftest import auth_headers

FIXTURE_INDEX_PATH = os.path.join(os.path.dirname(__file__), "fixtures", "spa_index.html")
DRAFT_SLUGS = ("rebuild-your-life-after-a-difficult-year", "fighting-battles-no-one-sees", "believe-in-your-potential")


@pytest.fixture(autouse=True)
def _fixture_index(app):
    app.config["SPA_INDEX_PATH"] = FIXTURE_INDEX_PATH


@pytest.fixture()
def author(app):
    from app.models.people import Author

    with app.app_context():
        db.session.add(Author(slug="wsf-editorial", name="WSF Editorial", status="active"))
        db.session.commit()
    return "wsf-editorial"


@pytest.fixture()
def token(client, app):
    from app.models.user import Role, User

    payload = {"email": "dear-sis-admin@example.com", "password": "supersecret1", "first_name": "Dee",
               "last_name": "Sis", "country_code": "US"}
    client.post("/api/v1/auth/register", json=payload)
    with app.app_context():
        user = User.query.filter_by(email=payload["email"]).first()
        user.roles.append(Role.query.filter_by(name="super_admin").first())
        db.session.commit()
    return client.post("/api/v1/auth/login", json={"email": payload["email"], "password": payload["password"]}).get_json()["data"]["access_token"]


def _prepare(app, author, apply=True):
    from app.services.dear_sis import prepare_dear_sis

    with app.app_context():
        return prepare_dear_sis(author, apply=apply)


# --- the command ---------------------------------------------------------------------------------


def test_dry_run_writes_nothing(app, author):
    from app.models.article import Article
    from app.models.taxonomy import Series, Topic

    report = _prepare(app, author, apply=False)
    assert [a["action"] for a in report["articles"]] == ["create (draft)"] * 3
    with app.app_context():
        assert Article.query.count() == 0 and Series.query.count() == 0 and Topic.query.count() == 0


def test_apply_creates_series_topics_and_drafts_only(app, author):
    from app.models.article import Article
    from app.models.taxonomy import Series, Topic

    _prepare(app, author)
    with app.app_context():
        series = Series.query.filter_by(slug="dear-sis").one()
        assert series.name == "Dear Sis," and series.status == "draft"
        assert series.subtitle == "Words for the woman becoming, rebuilding, healing and finding her way."
        topics = {t.slug: t for t in Topic.query.all()}
        assert len(topics) == 6 and {t.status for t in topics.values()} == {"draft"}
        assert topics["womens-health-life-stages"].disclaimer
        articles = Article.query.filter(Article.slug.in_(DRAFT_SLUGS)).all()
        assert len(articles) == 3
        for article in articles:
            assert article.status == "draft" and article.publish_date is None
            assert article.series_id == series.id
            assert article.ai_involvement == "ai_generated_reviewed" and article.human_reviewed is False
            assert article.seo["title"] and article.seo["description"] and article.excerpt
            assert "personal-growth-wellbeing" in {t.slug for t in article.topics} or "emotional-wellbeing-resilience" in {t.slug for t in article.topics}
            posters = [b for b in article.content if b.get("type") == "image"]
            assert len(posters) == 1 and posters[0]["posterPlaceholder"] and posters[0]["media"] is None
            assert posters[0]["alt"].startswith("A soft blush Women Shaping Futures poster")
            headings = [b for b in article.content if b.get("type") == "heading"]
            assert headings and all(b["level"] in (2, 3) for b in headings)  # the title is the only H1
            assert article.reading_time >= 4


def test_rerun_is_idempotent_and_never_overwrites(app, author):
    from app.models.article import Article
    from app.models.taxonomy import Series, Topic

    _prepare(app, author)
    with app.app_context():
        edited = Article.query.filter_by(slug=DRAFT_SLUGS[0]).one()
        edited.title = "Editor's own title"
        db.session.commit()
    report = _prepare(app, author)
    assert all(a["action"].startswith("skip") for a in report["articles"])
    assert report["series"]["action"] == "reuse"
    assert {t["action"] for t in report["topics"]} == {"reuse"}
    with app.app_context():
        assert Article.query.count() == 3 and Series.query.count() == 1 and Topic.query.count() == 6
        assert Article.query.filter_by(slug=DRAFT_SLUGS[0]).one().title == "Editor's own title"


def test_existing_topics_are_reused_not_duplicated_or_renamed(app, author):
    from app.models.article import Article
    from app.models.taxonomy import Topic

    with app.app_context():
        db.session.add_all([
            Topic(slug="personal-growth", name="Personal Growth", status="published"),
            Topic(slug="cash-and-savings", name="Money & Financial Independence", status="published"),
        ])
        db.session.commit()
    report = _prepare(app, author)
    by_proposed = {t["proposed"]: t for t in report["topics"]}
    assert by_proposed["personal-growth-wellbeing"] == {"proposed": "personal-growth-wellbeing", "action": "reuse",
                                                        "slug": "personal-growth", "name": "Personal Growth",
                                                        "status": "published"}
    assert by_proposed["money-financial-independence"]["slug"] == "cash-and-savings"
    with app.app_context():
        assert Topic.query.filter_by(slug="personal-growth-wellbeing").first() is None
        assert Topic.query.filter_by(slug="personal-growth").one().name == "Personal Growth"
        assert Topic.query.count() == 6
        article = Article.query.filter_by(slug="believe-in-your-potential").one()
        assert [t.slug for t in article.topics] == ["personal-growth"]


def test_taken_slug_is_skipped(app, author):
    from app.models.article import Redirect

    with app.app_context():
        db.session.add(Redirect(from_slug=DRAFT_SLUGS[1], to_slug="somewhere-else"))
        db.session.commit()
    report = _prepare(app, author)
    actions = {a["slug"]: a["action"] for a in report["articles"]}
    assert actions[DRAFT_SLUGS[1]] == "skip (slug used by redirect)"
    assert actions[DRAFT_SLUGS[0]] == "create (draft)"


def test_unknown_author_is_refused(app):
    from app.services.dear_sis import prepare_dear_sis

    with app.app_context(), pytest.raises(ValueError):
        prepare_dear_sis("nobody", apply=True)


def test_cli_dry_run_and_apply(app, author):
    runner = app.test_cli_runner()
    dry = runner.invoke(args=["dear-sis-drafts", "--author-slug", author])
    assert dry.exit_code == 0 and "Dry run" in dry.output
    applied = runner.invoke(args=["dear-sis-drafts", "--author-slug", author, "--apply"])
    assert applied.exit_code == 0 and "Applied" in applied.output and "create (draft)" in applied.output


# --- visibility and publication --------------------------------------------------------------------


def test_drafts_and_draft_series_are_not_public(client, app, author):
    _prepare(app, author)
    for slug in DRAFT_SLUGS:
        assert client.get(f"/api/v1/articles/{slug}").status_code == 404
    assert client.get("/api/v1/series/dear-sis").status_code == 404
    listed = client.get("/api/v1/articles?series=dear-sis").get_json()["data"]
    assert listed == []
    sitemap = client.get("/sitemap.xml").data.decode()
    assert "dear-sis" not in sitemap and DRAFT_SLUGS[0] not in sitemap


def _approve(client, token, slug):
    headers = auth_headers(token)
    assert client.post(f"/api/v1/articles/{slug}/submit-review", headers=headers).status_code == 200
    assert client.post(f"/api/v1/articles/{slug}/approve", headers=headers).status_code == 200


def _mark_reviewed(app, slug):
    from app.models.article import Article

    with app.app_context():
        Article.query.filter_by(slug=slug).one().human_reviewed = True
        db.session.commit()
    # Requests reuse the test's outer app context (and its session).
    db.session.expire_all()


def _fill_poster(app, slug):
    from app.models.article import Article

    with app.app_context():
        article = Article.query.filter_by(slug=slug).one()
        content = [dict(b) for b in article.content]
        for block in content:
            if block.get("posterPlaceholder"):
                block["media"] = {"id": 1, "public_url": "/uploads/poster.webp"}
        article.content = content
        db.session.commit()
    # Requests reuse the test's outer app context (and its session).
    db.session.expire_all()


def test_publish_requires_human_review_then_the_poster(client, app, author, token):
    slug = DRAFT_SLUGS[0]
    _prepare(app, author)
    _approve(client, token, slug)
    resp = client.post(f"/api/v1/articles/{slug}/publish", headers=auth_headers(token))
    assert resp.status_code == 422 and "human-reviewed" in resp.get_json()["error"]["message"]
    _mark_reviewed(app, slug)
    resp = client.post(f"/api/v1/articles/{slug}/publish", headers=auth_headers(token))
    assert resp.status_code == 422 and "poster placeholder" in resp.get_json()["error"]["message"]
    _fill_poster(app, slug)
    final = client.post(f"/api/v1/articles/{slug}/publish", headers=auth_headers(token))
    assert final.status_code == 200, final.get_json()
    assert client.get(f"/api/v1/articles/{slug}").status_code == 200


def test_schedule_refuses_an_unfilled_poster(client, app, author, token):
    slug = DRAFT_SLUGS[1]
    _prepare(app, author)
    _mark_reviewed(app, slug)
    _approve(client, token, slug)
    when = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    resp = client.post(f"/api/v1/articles/{slug}/schedule", json={"scheduledAt": when}, headers=auth_headers(token))
    assert resp.status_code == 422 and "poster placeholder" in resp.get_json()["error"]["message"]


def test_scheduler_never_publishes_an_unfilled_poster(app, author):
    from app.models.article import Article
    from app.services.articles_workflow import publish_due_articles

    slug = DRAFT_SLUGS[2]
    _prepare(app, author)
    with app.app_context():
        article = Article.query.filter_by(slug=slug).one()
        article.status = "scheduled"
        article.scheduled_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        db.session.commit()
        result = publish_due_articles()
        assert result["published"] == [] and result["failed"][0]["error"] == "Poster placeholder has no image yet."
        assert Article.query.filter_by(slug=slug).one().status == "scheduled"


def test_poster_placeholder_key_is_sanitized():
    from app.services.content_blocks import sanitize_content_blocks

    kept, dropped = sanitize_content_blocks([
        {"type": "image", "media": None, "posterPlaceholder": "dear-sis-rebuild"},
        {"type": "image", "media": None, "posterPlaceholder": "<script>x</script>"},
    ])
    assert kept["posterPlaceholder"] == "dear-sis-rebuild"
    assert "posterPlaceholder" not in dropped


# --- series archive, SEO and homepage -------------------------------------------------------------


def _publish_series_with_story(app, author, topic_status="published"):
    """Publish the series and the first draft (poster filled) directly."""
    from app.models.article import Article
    from app.models.taxonomy import Series, Topic

    _prepare(app, author)
    _fill_poster(app, DRAFT_SLUGS[0])
    with app.app_context():
        Series.query.filter_by(slug="dear-sis").one().status = "published"
        for topic in Topic.query.all():
            topic.status = topic_status
        article = Article.query.filter_by(slug=DRAFT_SLUGS[0]).one()
        article.status, article.human_reviewed, article.publish_date = "published", True, datetime.now(timezone.utc)
        db.session.commit()


def test_empty_published_series_is_noindex_until_its_first_story(client, app, author):
    from app.models.taxonomy import Series

    _prepare(app, author)
    with app.app_context():
        Series.query.filter_by(slug="dear-sis").one().status = "published"
        db.session.commit()
    html = client.get("/series/dear-sis").data.decode()
    assert 'content="noindex, follow"' in html
    assert "/series/dear-sis" not in client.get("/sitemap.xml").data.decode()


def test_series_with_a_story_is_indexed_and_lists_its_topics(client, app, author):
    _publish_series_with_story(app, author)
    html = client.get("/series/dear-sis").data.decode()
    assert 'content="index, follow"' in html and "<h1" in html
    assert "/series/dear-sis" in client.get("/sitemap.xml").data.decode()
    data = client.get("/api/v1/series/dear-sis").get_json()["data"]
    assert [a["slug"] for a in data["articles"]] == [DRAFT_SLUGS[0]]
    assert [t["slug"] for t in data["topics"]] == sorted(
        ["personal-growth-wellbeing", "emotional-wellbeing-resilience", "motherhood-life-transitions"],
        key=lambda s: {"emotional-wellbeing-resilience": "Emotional", "motherhood-life-transitions": "Motherhood",
                       "personal-growth-wellbeing": "Personal"}[s])
    assert all(t["articleCount"] == 1 for t in data["topics"])
    # Topic filter on the existing articles list, combined with the series.
    filtered = client.get("/api/v1/articles?series=dear-sis&topic=motherhood-life-transitions").get_json()["data"]
    assert [a["slug"] for a in filtered] == [DRAFT_SLUGS[0]]


def test_draft_topics_never_become_archive_filters(client, app, author):
    _publish_series_with_story(app, author, topic_status="draft")
    assert client.get("/api/v1/series/dear-sis").get_json()["data"]["topics"] == []


def test_homepage_series_section_shows_featured_picks_first(client, app, author):
    from app.models.article import Article
    from app.models.cms import HomepageModule
    from app.services.homepage import compute_module_warnings

    _publish_series_with_story(app, author)
    for slug in DRAFT_SLUGS[1:]:
        _fill_poster(app, slug)
    with app.app_context():
        base = datetime.now(timezone.utc)
        for offset, slug in enumerate(DRAFT_SLUGS):
            article = Article.query.filter_by(slug=slug).one()
            article.status, article.human_reviewed = "published", True
            article.publish_date = base - timedelta(days=offset)  # DRAFT_SLUGS[2] is the oldest
        outsider = Article(slug="not-in-series", title="Elsewhere", status="published", author_id=article.author_id,
                           publish_date=base, content=[])
        db.session.add(outsider)
        module = HomepageModule(type="series_feature", enabled=True, sort_order=1, heading="Dear Sis,",
                                subheading="Words for the woman becoming.",
                                config={"seriesSlug": "dear-sis", "itemCount": 2, "tone": "blush", "eyebrow": "New series",
                                        "articleSlugs": ["not-in-series", DRAFT_SLUGS[2]]})
        db.session.add(module)
        db.session.commit()
        warnings = compute_module_warnings(module)
        assert any("not in this series" in w for w in warnings)
    payload = client.get("/api/v1/public/homepage").get_json()["data"]
    section = next(m for m in payload if m["type"] == "series_feature")
    assert [a["slug"] for a in section["initial_data"]["articles"]] == [DRAFT_SLUGS[2], DRAFT_SLUGS[0]]
    assert section["config"]["tone"] == "blush" and section["subheading"] == "Words for the woman becoming."


def test_hidden_homepage_section_is_not_served(client, app, author):
    from app.models.cms import HomepageModule

    _publish_series_with_story(app, author)
    with app.app_context():
        db.session.add(HomepageModule(type="series_feature", enabled=False, sort_order=1, config={"seriesSlug": "dear-sis"}))
        db.session.commit()
    payload = client.get("/api/v1/public/homepage").get_json()["data"]
    assert not any(m["type"] == "series_feature" for m in payload)


def test_homepage_first_paint_matches_the_series_section_options(client, app, author):
    from app.models.cms import HomepageModule
    from app.services import first_paint as fp

    _publish_series_with_story(app, author)
    with app.app_context():
        db.session.add(HomepageModule(type="series_feature", enabled=True, sort_order=1, heading=None,
                                      subheading="Words for the woman becoming.",
                                      config={"seriesSlug": "dear-sis", "tone": "blush", "eyebrow": "New series",
                                              "viewAllLabel": "Read all Dear Sis, stories"}))
        db.session.commit()
    html = client.get("/").data.decode()
    assert fp.BLUSH_SECTION in html and "New series" in html and "Read all Dear Sis, stories" in html
    assert ">Dear Sis,</h2>" in html  # heading falls back to the series name
    assert "Words for the woman becoming." in html


def test_server_poster_detection_matches_the_frontend_rule():
    from app.services.first_paint import _is_portrait, article_card, POSTER_CARD_IMG

    poster = {"public_url": "/p.webp", "variants": {"card": {"url": "/p-card.webp", "width": 600, "height": 750}}}
    assert _is_portrait(poster) and _is_portrait({"width": 1000, "height": 1000})
    assert not _is_portrait({"variants": {"card": {"width": 900, "height": 600}}}) and not _is_portrait(None)
    card = {"slug": "s", "title": "T", "hero_media": poster}
    assert POSTER_CARD_IMG in article_card(card, poster_aware=True)
    assert POSTER_CARD_IMG not in article_card(card)


# --- media workflow: Studio-shaped poster saves, and no placeholder on a public page --------------


def _poster_media(app):
    from app.models.media import Media

    with app.app_context():
        media = Media(original_filename="test-fixture-poster.png", stored_filename="test-fixture-poster.webp",
                      file_path="/tmp/test-fixture-poster.webp", public_url="/media/originals/test-fixture-poster.webp",
                      mime_type="image/webp", width=1080, height=1350, alt_text="TEST FIXTURE poster")
        db.session.add(media)
        db.session.commit()
        return media.id


def _studio_media(media_id):
    """The object the Studio image block stores: api/media.js mapMedia(), as MediaPicker hands it over."""
    return {"id": media_id, "mediaPath": "/media/originals/test-fixture-poster.webp",
            "url": "/media/originals/test-fixture-poster.webp", "altText": "TEST FIXTURE poster",
            "width": 1080, "height": 1350, "mimeType": "image/webp",
            "variants": {"card": {"url": "/media/card/test-fixture-poster_card.webp", "width": 512, "height": 640},
                         "large": {"url": "/media/large/test-fixture-poster_large.webp", "width": 1024, "height": 1280}}}


def _save_poster_through_the_editor(client, app, token, slug, media):
    """PUT the article the way the Studio editor does, with the poster block's media replaced."""
    article = client.get(f"/api/v1/articles/{slug}", headers=auth_headers(token)).get_json()["data"]
    content = [dict(b) for b in article["content"]]
    for block in content:
        if block.get("posterPlaceholder"):
            block["media"] = media
    payload = {"title": article["title"], "authorSlug": article["author"]["slug"], "status": article["status"],
               "content": content}
    return client.put(f"/api/v1/articles/{slug}", json=payload, headers=auth_headers(token))


def _poster_block(body):
    return next(b for b in body["content"] if b.get("type") == "image" and b.get("posterPlaceholder"))


def test_studio_poster_save_keeps_dimensions_and_variants_and_publishes(client, app, author, token):
    slug = DRAFT_SLUGS[0]
    _prepare(app, author)
    _mark_reviewed(app, slug)
    media_id = _poster_media(app)
    resp = _save_poster_through_the_editor(client, app, token, slug, _studio_media(media_id))
    assert resp.status_code == 200, resp.get_json()
    _approve(client, token, slug)
    assert client.post(f"/api/v1/articles/{slug}/publish", headers=auth_headers(token)).status_code == 200

    public = client.get(f"/api/v1/articles/{slug}").get_json()["data"]  # anonymous reader
    media = _poster_block(public)["media"]
    assert media["id"] == media_id and (media["width"], media["height"]) == (1080, 1350)
    assert media["variants"]["card"] == {"url": "/media/card/test-fixture-poster_card.webp", "width": 512, "height": 640}
    # No image block on the public page is left without its image.
    assert all(b.get("media") for b in public["content"] if b.get("type") == "image")


def test_a_published_poster_cannot_be_removed_again(client, app, author, token):
    slug = DRAFT_SLUGS[0]
    _prepare(app, author)
    _mark_reviewed(app, slug)
    media_id = _poster_media(app)
    assert _save_poster_through_the_editor(client, app, token, slug, _studio_media(media_id)).status_code == 200
    _approve(client, token, slug)
    assert client.post(f"/api/v1/articles/{slug}/publish", headers=auth_headers(token)).status_code == 200

    resp = _save_poster_through_the_editor(client, app, token, slug, None)
    assert resp.status_code == 422 and "poster placeholder" in resp.get_json()["error"]["message"]
    db.session.expire_all()
    assert _poster_block(client.get(f"/api/v1/articles/{slug}").get_json()["data"])["media"]["id"] == media_id


def test_a_poster_in_use_cannot_be_deleted_from_the_media_library(client, app, author, token):
    slug = DRAFT_SLUGS[0]
    _prepare(app, author)
    media_id = _poster_media(app)
    assert _save_poster_through_the_editor(client, app, token, slug, _studio_media(media_id)).status_code == 200
    resp = client.delete(f"/api/v1/media/{media_id}", headers=auth_headers(token))
    assert resp.status_code == 409, resp.get_json()
