"""Phase 4: Women Who Shaped History — configuration, vocabularies with
stable ids, article assignment, published-only public API, filters,
homepage module, SEO shell, sitemap and permissions. No content is seeded."""
from datetime import datetime, timedelta, timezone

import pytest

from app.extensions import db
from app.models.article import Article
from app.models.cms import HomepageModule
from app.models.people import Author, Person
from app.models.user import Role, User
from tests.conftest import auth_headers


@pytest.fixture()
def editor(client, app):
    with app.app_context():
        user = User(email="hist-editor@example.invalid", first_name="H", last_name="E", is_active=True)
        user.set_password("supersecret1")
        user.roles.append(Role.query.filter_by(name="editor").first())
        db.session.add(user)
        db.session.commit()
    token = client.post("/api/v1/auth/login", json={"email": "hist-editor@example.invalid",
                                                    "password": "supersecret1"}).get_json()["data"]["access_token"]
    return auth_headers(token)


def _put(client, h, **config):
    return client.put("/api/v1/admin/history", json=config, headers=h)


def _story(app, slug, status="published", people=(), history=True, publish_days_ago=1, **fields):
    with app.app_context():
        author = Author.query.filter_by(slug="hist-author").first()
        if author is None:
            author = Author(name="Hist Author", slug="hist-author")
            db.session.add(author)
            db.session.flush()
        article = Article(title=slug.replace("-", " ").title(), slug=slug, status=status, content=[], author_id=author.id,
                          excerpt=f"About {slug}", history_section=history,
                          publish_date=datetime.now(timezone.utc) - timedelta(days=publish_days_ago), **fields)
        article.related_people = [Person.query.filter_by(slug=p).one() for p in people]
        db.session.add(article)
        db.session.commit()


def _person(app, slug, country="RW", status="published"):
    with app.app_context():
        db.session.add(Person(name=slug.replace("-", " ").title(), slug=slug, country_code=country, status=status))
        db.session.commit()


def test_hidden_by_default_everywhere(client, app):
    _story(app, "s1")
    assert client.get("/api/v1/history").status_code == 404
    assert client.get("/api/v1/history/stories").status_code == 404
    assert client.get("/women-who-shaped-history").status_code == 404
    assert "women-who-shaped-history" not in client.get("/sitemap.xml").get_data(as_text=True)


def test_studio_permissions(client, app, editor):
    assert client.get("/api/v1/admin/history").status_code == 401
    member = client.post("/api/v1/auth/register", json={"email": "m@example.invalid", "password": "supersecret1",
                                                         "first_name": "M", "last_name": "M"}).get_json()["data"]
    assert client.put("/api/v1/admin/history", json={"visible": True},
                      headers=auth_headers(member["access_token"])).status_code == 403
    assert client.get("/api/v1/admin/history", headers=editor).status_code == 200


def test_vocabulary_ids_are_stable_and_in_use_entries_need_reassignment(client, app, editor):
    res = _put(client, editor, collections=[{"label": "Champions of Education"}, {"label": "Women Who Changed Laws"}])
    ids = [c["id"] for c in res.get_json()["data"]["config"]["collections"]]
    assert ids == ["champions-of-education", "women-who-changed-laws"]
    _story(app, "edu-story", history_collection_slugs=["champions-of-education"])
    # Renaming keeps the id, so the assignment survives.
    renamed = _put(client, editor, collections=[{"id": "champions-of-education", "label": "Education Pioneers"},
                                                {"id": "women-who-changed-laws", "label": "Women Who Changed Laws"}])
    assert renamed.status_code == 200
    with app.app_context():
        assert Article.query.filter_by(slug="edu-story").one().history_collection_slugs == ["champions-of-education"]
    # Deleting a used entry is refused without an explicit reassignment…
    blocked = _put(client, editor, collections=[{"id": "women-who-changed-laws", "label": "Women Who Changed Laws"}])
    assert blocked.status_code == 409 and blocked.get_json()["error"]["code"] == "history_entry_in_use"
    # …and allowed with one, moving the article.
    moved = _put(client, editor, collections=[{"id": "women-who-changed-laws", "label": "Women Who Changed Laws"}],
                 reassign={"collections": {"champions-of-education": "women-who-changed-laws"}})
    assert moved.status_code == 200
    with app.app_context():
        assert Article.query.filter_by(slug="edu-story").one().history_collection_slugs == ["women-who-changed-laws"]


def test_article_editor_assignment_validates_ids(client, app, editor):
    _put(client, editor, impactAreas=[{"label": "Girls' education"}])
    _story(app, "plain", history=False)
    base = {"title": "Plain", "authorSlug": "hist-author", "content": [{"type": "paragraph", "text": "x"}],
            "status": "published"}
    ok = client.put("/api/v1/articles/plain", headers=editor,
                    json={**base, "historySection": True, "historyPeriodSlugs": ["20th-century"],
                          "impactAreaSlugs": ["girls-education"]})
    assert ok.status_code == 200, ok.get_json()
    with app.app_context():
        a = Article.query.filter_by(slug="plain").one()
        assert a.history_section and a.history_period_slugs == ["20th-century"] and a.slug == "plain"  # URL unchanged
    bad = client.put("/api/v1/articles/plain", headers=editor, json={**base, "historyCollectionSlugs": ["nope"]})
    assert bad.status_code == 422 and "historyCollectionSlugs" in bad.get_json()["error"]["details"]
    removed = client.put("/api/v1/articles/plain", headers=editor, json={**base, "historySection": False})
    assert removed.status_code == 200
    with app.app_context():
        assert Article.query.filter_by(slug="plain").one().history_section is False


def test_public_section_only_published_and_no_private_people(client, app, editor):
    _person(app, "theresa-example", "RW")
    _person(app, "private-person", "KE", status="draft")
    _story(app, "lead", people=("theresa-example", "private-person"))
    _story(app, "draft-story", status="draft")
    _story(app, "scheduled-story", status="scheduled")
    _story(app, "not-in-section", history=False)
    assert _put(client, editor, visible=True, featuredArticleSlugs=["lead"]).status_code == 200
    data = client.get("/api/v1/history").get_json()["data"]
    assert data["featured"]["slug"] == "lead"
    assert [w["slug"] for w in data["featured"]["women"]] == ["theresa-example"]
    assert "private-person" not in str(data)
    stories = client.get("/api/v1/history/stories").get_json()["data"]
    assert [s["slug"] for s in stories] == ["lead"]
    assert data["regions"] == [{"region": "Africa", "countries": [{"code": "RW", "name": "Rwanda"}]}]


def test_featured_must_be_a_section_story(client, app, editor):
    _story(app, "outsider", history=False)
    res = _put(client, editor, featuredArticleSlugs=["outsider"])
    assert res.status_code == 422 and "featuredArticleSlugs" in res.get_json()["error"]["details"]


def test_filters_search_and_pagination(client, app, editor):
    _person(app, "ada-example", "RW")
    _person(app, "bea-example", "US")
    _put(client, editor, visible=True, collections=[{"label": "Science and Innovation"}], display={"perPage": 6})
    _story(app, "rwanda-story", people=("ada-example",), history_period_slugs=["20th-century"],
           history_collection_slugs=["science-and-innovation"])
    _story(app, "us-story", people=("bea-example",), history_period_slugs=["19th-century"])
    for i in range(7):
        _story(app, f"filler-{i}", publish_days_ago=10 + i)

    def slugs(qs):
        return [s["slug"] for s in client.get(f"/api/v1/history/stories?{qs}").get_json()["data"]]
    assert slugs("country=RW") == ["rwanda-story"]
    assert slugs("continent=Africa") == ["rwanda-story"]
    assert slugs("period=19th-century") == ["us-story"]
    assert slugs("collection=science-and-innovation") == ["rwanda-story"]
    assert slugs("q=Bea") == ["us-story"]
    page1 = client.get("/api/v1/history/stories").get_json()
    assert len(page1["data"]) == 6 and page1["meta"]["total"] == 9 and page1["meta"]["total_pages"] == 2
    assert len(client.get("/api/v1/history/stories?page=2").get_json()["data"]) == 3
    for bad in ("collection=nope", "period=nope", "country=ZZ", "continent=Atlantis", "page=x"):
        assert client.get(f"/api/v1/history/stories?{bad}").status_code == 422, bad


def test_shell_seo_and_sitemap_when_visible(client, app, editor):
    from tests.test_spa_shell_structured_data_phase2a import _structured_data_json_by_attr, _use_fixture_index

    _use_fixture_index(app)
    _story(app, "seo-story")
    _put(client, editor, visible=True, seo={"title": "History | WSF", "description": "Remarkable women."})
    page = client.get("/women-who-shaped-history")
    html = page.get_data(as_text=True)
    assert page.status_code == 200 and "<title>History | WSF</title>" in html
    assert 'rel="canonical" href="' in html and "/women-who-shaped-history" in html
    crumbs = _structured_data_json_by_attr(html, "data-breadcrumb-structured-data")
    assert crumbs["itemListElement"][-1]["name"] == "Women Who Shaped History"
    collection = _structured_data_json_by_attr(html, "data-collection-structured-data")
    assert collection["@type"] == "CollectionPage" and collection["mainEntity"]["itemListElement"][0]["url"].endswith("/seo-story")
    assert "/women-who-shaped-history" in client.get("/sitemap.xml").get_data(as_text=True)


def test_homepage_module_hidden_when_empty_and_resolves_section_stories(client, app, editor):
    from app.services.homepage_editorial import resolve_homepage

    with app.app_context():
        other = HomepageModule(type="latest_stories", enabled=True, sort_order=0, config={"itemCount": 3})
        module = HomepageModule(type="women_history", enabled=True, sort_order=1, config={"source": "history", "itemCount": 2})
        db.session.add_all([other, module])
        db.session.commit()
        mid, oid = module.id, other.id
    _story(app, "hist-a")
    with app.app_context():  # hidden section -> no stories, module renders nothing
        initial, _r, _s = resolve_homepage([db.session.get(HomepageModule, oid), db.session.get(HomepageModule, mid)])
        assert initial[mid]["articles"] == []
    _put(client, editor, visible=True, featuredArticleSlugs=["hist-a"])
    _story(app, "hist-b", publish_days_ago=3)
    _story(app, "regular", history=False, publish_days_ago=0)
    with app.app_context():
        initial, _r, _s = resolve_homepage([db.session.get(HomepageModule, mid)])
        assert [a["slug"] for a in initial[mid]["articles"]] == ["hist-a", "hist-b"]
        assert HomepageModule.query.count() == 2  # existing modules untouched
