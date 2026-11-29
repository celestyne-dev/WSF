"""Article <-> People relationships through the Studio editor's real payload:
draft save, publish, schedule, edit, removal, invalid/duplicate entries and
public exposure. (Phase A item 2.)"""
from datetime import datetime, timedelta, timezone

from app.extensions import db
from app.models.people import Person
from tests.conftest import auth_headers
from tests.test_article_workflow import author_slug, editor_token  # noqa: F401


def _person(client, h, name, status="published"):
    slug = client.post("/api/v1/people", json={"name": name}, headers=h).get_json()["data"]["slug"]
    if status == "published":
        client.put(f"/api/v1/people/{slug}", json={"name": name, "status": "published"}, headers=h)
    return slug


def _editor_payload(author, people, **extra):
    # The exact shape AdminArticleEditor.jsx sends.
    return {"title": extra.pop("title", "Theresa's story"), "slug": "", "subtitle": None, "excerpt": None,
            "heroMediaId": None, "heroImageCaption": None, "heroImageCredit": None, "authorSlug": author,
            "categorySlug": None, "topicSlugs": [], "seriesSlug": None, "tagSlugs": [], "relatedPersonSlugs": people,
            "experts": [], "editorialUpdatedAt": None, "status": "draft", "featured": False, "promoted": False,
            "isSponsored": False, "sponsor": None, "sponsorId": None, "publishDate": None,
            "seo": {"title": None, "description": None, "canonical": None, "ogImageMediaId": None},
            "content": [{"type": "paragraph", "text": "Body."}], "sources": [], "commentsMode": "on",
            "aiInvolvement": "none", "humanReviewed": False, "aiDisclosureRequired": False,
            "aiDisclosureText": None, "aiEditorialNotes": None, **extra}


def _publish(client, h, slug):
    for step in ("submit-review", "approve", "publish"):
        assert client.post(f"/api/v1/articles/{slug}/{step}", headers=h).status_code == 200, step


def _related(client, h, slug):
    return [p["slug"] for p in client.get(f"/api/v1/articles/{slug}", headers=h).get_json()["data"]["related_people"]]


def test_create_draft_publish_edit_and_remove(client, app, editor_token, author_slug):  # noqa: F811
    h = auth_headers(editor_token)
    a, b = _person(client, h, "Ada Example"), _person(client, h, "Bea Example")
    res = client.post("/api/v1/articles", json=_editor_payload(author_slug, [a, b]), headers=h)
    assert res.status_code == 201
    slug = res.get_json()["data"]["slug"]
    assert _related(client, h, slug) == [a, b]                        # saved in draft, order kept
    _publish(client, h, slug)
    assert _related(client, h, slug) == [a, b]
    # Edit the published article: drop one person, keep the other.
    put = client.put(f"/api/v1/articles/{slug}", json=_editor_payload(author_slug, [b], status="published", slug=slug),
                     headers=h)
    assert put.status_code == 200 and _related(client, h, slug) == [b]
    with app.app_context():
        assert Person.query.filter_by(slug=a).count() == 1           # removal never deletes the profile
    # The public profile's story list shows it; the removed person's doesn't.
    assert [x["slug"] for x in client.get(f"/api/v1/articles?person={b}").get_json()["data"]] == [slug]
    assert client.get(f"/api/v1/articles?person={a}").get_json()["data"] == []


def test_scheduled_publication_keeps_relationships(client, app, editor_token, author_slug):  # noqa: F811
    h = auth_headers(editor_token)
    a = _person(client, h, "Cleo Example")
    slug = client.post("/api/v1/articles", json=_editor_payload(author_slug, [a]), headers=h).get_json()["data"]["slug"]
    client.post(f"/api/v1/articles/{slug}/submit-review", headers=h)
    client.post(f"/api/v1/articles/{slug}/approve", headers=h)
    at = (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()
    assert client.post(f"/api/v1/articles/{slug}/schedule", json={"scheduledAt": at}, headers=h).status_code == 200
    from app.services.articles_workflow import publish_due_articles

    with app.app_context():
        assert publish_due_articles(as_of=datetime.now(timezone.utc) + timedelta(minutes=10))["failed"] == []
    assert _related(client, h, slug) == [a]


def test_unpublished_people_and_drafts_are_not_exposed(client, app, editor_token, author_slug):  # noqa: F811
    h = auth_headers(editor_token)
    draft_person = _person(client, h, "Private Person", status="draft")
    slug = client.post("/api/v1/articles", json=_editor_payload(author_slug, [draft_person]),
                       headers=h).get_json()["data"]["slug"]
    assert client.get(f"/api/v1/articles?person={draft_person}").get_json()["data"] == []  # article still a draft
    _publish(client, h, slug)
    public = client.get(f"/api/v1/articles/{slug}").get_json()["data"]
    assert all(p.get("slug") != draft_person for p in public.get("related_people", []))


def test_invalid_and_duplicate_entries_get_specific_messages(client, app, editor_token, author_slug):  # noqa: F811
    h = auth_headers(editor_token)
    a = _person(client, h, "Dee Example")
    dup = client.post("/api/v1/articles", json=_editor_payload(author_slug, [a, a, f" {a} "]), headers=h)
    assert dup.status_code == 201 and _related(client, h, dup.get_json()["data"]["slug"]) == [a]
    for bad in ([{"slug": a}], [7], [None], [""]):
        res = client.post("/api/v1/articles", json=_editor_payload(author_slug, bad, title="Bad"), headers=h)
        err = res.get_json()["error"]
        assert res.status_code == 422 and "relatedPersonSlugs" in err["details"], bad
    missing = client.post("/api/v1/articles", json=_editor_payload(author_slug, ["ghost"], title="Ghost"), headers=h)
    err = missing.get_json()["error"]
    assert missing.status_code == 404 and "ghost" in err["message"] and "relatedPersonSlugs" in err["details"]
    # A failed save changes nothing.
    with app.app_context():
        from app.models.article import Article

        assert Article.query.filter(Article.title.in_(["Bad", "Ghost"])).count() == 0
