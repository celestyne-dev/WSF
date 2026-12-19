"""AdSense Phase 3: Studio's per-article "No advertising on this story".

articles.ads_excluded (migration e2a4c6e8f0b1), default false. Changing it
needs the publish tier (articles.manage / articles.publish); an author's
ordinary save never touches it. Each change has its own audit entry. It
never reaches public payloads. FICTIONAL data only.
"""
import uuid

from app.extensions import db
from tests.conftest import auth_headers
from tests.test_ad_eligibility import _article, _save_ads
from tests.test_usd_only_pricing import _register


def _account(n):
    return {"email": f"adx-{n}-{uuid.uuid4().hex[:6]}@example.invalid", "password": "supersecret1",
            "first_name": "Fictional", "last_name": "Editor", "country_code": "KE"}


def _author_slug(app, article_slug):
    from app.models.article import Article

    with app.app_context():
        return Article.query.filter_by(slug=article_slug).one().author.slug


def _payload(client, token, slug, **extra):
    data = client.get(f"/api/v1/articles/{slug}", headers=auth_headers(token)).get_json()["data"]
    body = {"title": data["title"], "slug": slug, "authorSlug": data["author"]["slug"], "status": data["status"],
            "excerpt": data["excerpt"], "content": data["content"]}
    body.update(extra)
    return body


def _put(client, token, slug, **extra):
    return client.put(f"/api/v1/articles/{slug}", json=_payload(client, token, slug, **extra), headers=auth_headers(token))


def _stored(app, slug):
    from app.models.article import Article

    with app.app_context():
        return Article.query.filter_by(slug=slug).one().ads_excluded


def _audit(app, slug):
    from app.models.article import Article
    from app.models.audit import AuditLog

    with app.app_context():
        article_id = str(Article.query.filter_by(slug=slug).one().id)
        rows = AuditLog.query.filter_by(action="article.ads_exclusion", entity_id=article_id).order_by(AuditLog.id).all()
        return [r.changes for r in rows]


def _reason(client, slug):
    res = client.get("/api/v1/ads/eligibility", query_string={"kind": "article", "slug": slug})
    return res.get_json()["data"]["reason"]


def test_default_off_and_invisible_to_the_public(client, app):
    editor = _register(client, app, _account("ed"), role="editor")
    slug = _article(app)
    assert _stored(app, slug) is False
    staff = client.get(f"/api/v1/articles/{slug}", headers=auth_headers(editor)).get_json()["data"]
    assert staff["ads_excluded"] is False
    public = client.get(f"/api/v1/articles/{slug}").get_json()["data"]
    assert "ads_excluded" not in public and "adsExcluded" not in str(public)
    assert "ads_excluded" not in client.get(f"/{slug}").get_data(as_text=True)  # first-paint bootstrap
    listing = client.get("/api/v1/articles").get_json()
    assert "ads_excluded" not in str(listing)


def test_editor_turns_advertising_off_and_on_with_audit(client, app):
    editor = _register(client, app, _account("ed"), role="editor")
    slug = _article(app)
    _save_ads(app)
    assert _reason(client, slug) == "eligible"
    res = _put(client, editor, slug, adsExcluded=True)
    assert res.status_code == 200, res.get_json()
    assert res.get_json()["data"]["ads_excluded"] is True
    assert _stored(app, slug) is True
    assert _reason(client, slug) == "editor_excluded"
    assert _audit(app, slug) == [{"adsExcluded": {"from": False, "to": True}}]
    # A save without a change writes no new exclusion entry.
    assert _put(client, editor, slug, adsExcluded=True).status_code == 200
    assert len(_audit(app, slug)) == 1
    assert _put(client, editor, slug, adsExcluded=False).status_code == 200
    assert _reason(client, slug) == "eligible"
    assert _audit(app, slug)[-1] == {"adsExcluded": {"from": True, "to": False}}


def test_omitted_keeps_the_stored_choice(client, app):
    editor = _register(client, app, _account("ed"), role="editor")
    slug = _article(app)
    assert _put(client, editor, slug, adsExcluded=True).status_code == 200
    body = _payload(client, editor, slug)
    assert "adsExcluded" not in body
    assert client.put(f"/api/v1/articles/{slug}", json=body, headers=auth_headers(editor)).status_code == 200
    assert _stored(app, slug) is True


def test_authors_cannot_change_it_but_can_still_save(client, app):
    from app.models.article import Article
    from app.models.user import User

    editor = _register(client, app, _account("ed"), role="editor")
    payload = _account("author")
    author = _register(client, app, payload, role="author")
    slug = _article(app, status="draft")
    with app.app_context():
        article = Article.query.filter_by(slug=slug).one()
        article.created_by_id = User.query.filter_by(email=payload["email"]).one().id
        db.session.commit()
    res = _put(client, author, slug, adsExcluded=True)
    assert res.status_code == 403
    assert "adsExcluded" in res.get_json()["error"]["details"]
    assert _stored(app, slug) is False
    assert _put(client, author, slug, title="Retitled by the author").status_code == 200  # ordinary save
    assert _put(client, editor, slug, adsExcluded=True).status_code == 200
    # The author's later saves (unchanged value, or none) keep the editor's choice.
    assert _put(client, author, slug, adsExcluded=True, title="Again").status_code == 200
    assert _put(client, author, slug, title="Once more").status_code == 200
    assert _stored(app, slug) is True
    assert _put(client, author, slug, adsExcluded=False).status_code == 403
    assert _stored(app, slug) is True


def test_new_article_can_start_excluded(client, app):
    editor = _register(client, app, _account("ed"), role="editor")
    author_slug = _author_slug(app, _article(app))
    res = client.post("/api/v1/articles", json={"title": "Fictional new story", "authorSlug": author_slug,
                                                "status": "draft", "adsExcluded": True,
                                                "content": [{"type": "paragraph", "text": "Body."}]},
                      headers=auth_headers(editor))
    assert res.status_code == 201, res.get_json()
    assert res.get_json()["data"]["ads_excluded"] is True


def test_rejects_non_boolean(client, app):
    editor = _register(client, app, _account("ed"), role="editor")
    slug = _article(app)
    assert _put(client, editor, slug, adsExcluded="yes").status_code in (400, 422)
    assert _stored(app, slug) is False


def test_migration_is_the_single_head():
    from pathlib import Path

    from alembic.config import Config
    from alembic.script import ScriptDirectory

    root = Path(__file__).resolve().parents[1] / "migrations"
    config = Config()
    config.set_main_option("script_location", str(root))
    script = ScriptDirectory.from_config(config)
    assert script.get_heads() == ["e2a4c6e8f0b1"]
    assert script.get_revision("e2a4c6e8f0b1").down_revision == "d6b3d5f7a9c1"
