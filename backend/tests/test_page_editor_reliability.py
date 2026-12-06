"""Platform hardening Batch A: the system-page content-loss incident.

Production: the Cookie Policy (~70 blocks) and Editorial Policy (~106
blocks) were saved with only their original 6 blocks after "Mark reviewed"
reset the editor. The frontend fix keeps the draft; these tests pin the
server side of the workflow: long policies persist in full, review never
touches content or the effective date, saves and their revisions are one
transaction, and a stale editor is told about newer changes instead of
silently overwriting them.
"""
import pytest

from tests.conftest import auth_headers
from tests.test_pages_cms import _make_system_page, editor_token, no_permission_token  # noqa: F401


def policy_blocks(count, label):
    blocks = []
    for i in range(count):
        kind = i % 5
        if kind == 0:
            blocks.append({"type": "heading", "level": 2 + (i % 3), "text": f"{label} section {i}"})
        elif kind == 1:
            blocks.append({"type": "paragraph", "text": f"{label} paragraph {i} with <strong>bold</strong> and "
                                                        f'<a href="https://example.org/{i}">a link</a>.'})
        elif kind == 2:
            blocks.append({"type": "list", "style": "bullet", "items": [f"{label} item {i}.{j}" for j in range(3)]})
        elif kind == 3:
            blocks.append({"type": "highlight", "title": f"Note {i}", "text": f"{label} callout {i}."})
        else:
            blocks.append({"type": "divider"})
    return blocks


@pytest.mark.parametrize("key,count", [("cookies", 70), ("editorial-policy", 106)])
def test_long_policy_persists_in_full_and_review_changes_nothing_else(client, app, editor_token, key, count):  # noqa: F811
    h = auth_headers(editor_token)
    page_id = _make_system_page(app, key=key)
    loaded = client.get(f"/api/v1/pages/{page_id}", headers=h).get_json()["data"]
    blocks = policy_blocks(count, key)
    payload = {"title": loaded["title"], "subtitle": "Updated subtitle", "content": blocks, "effectiveDate": "2026-12-01",
               "seo": {"title": "SEO title", "description": "A real meta description.", "canonical": None, "ogImageMediaId": None},
               "expectedUpdatedAt": loaded["updated_at"]}
    saved = client.put(f"/api/v1/pages/{page_id}", headers=h, json=payload)
    assert saved.status_code == 200, saved.get_json()
    saved = saved.get_json()["data"]
    assert len(saved["content"]) == count
    # Reload: every field is there.
    again = client.get(f"/api/v1/pages/{page_id}", headers=h).get_json()["data"]
    assert len(again["content"]) == count and again["subtitle"] == "Updated subtitle"
    assert again["seo"]["description"] == "A real meta description." and again["effective_date"] == "2026-12-01"
    # The revision written with the save holds the full content.
    from app.models.page import PageRevision

    latest = PageRevision.query.filter_by(page_id=page_id).order_by(PageRevision.id.desc()).first()
    assert latest.note == "Updated" and len(latest.data["content"]) == count
    # Review: metadata only, with the version the reviewer saw.
    reviewed = client.put(f"/api/v1/pages/{page_id}/review", headers=h, json={"expectedUpdatedAt": again["updated_at"]})
    assert reviewed.status_code == 200
    reviewed = reviewed.get_json()["data"]
    assert reviewed["last_reviewed_at"] and len(reviewed["content"]) == count
    assert reviewed["effective_date"] == "2026-12-01" and reviewed["subtitle"] == "Updated subtitle"
    public = client.get(f"/api/v1/pages/public/{key}").get_json()["data"]
    assert len(public["content"]) == count and public["effective_date"] == "2026-12-01"


def test_stale_editor_gets_a_conflict_instead_of_overwriting(client, app, editor_token):  # noqa: F811
    h = auth_headers(editor_token)
    page_id = _make_system_page(app, key="privacy")
    tab_a = client.get(f"/api/v1/pages/{page_id}", headers=h).get_json()["data"]
    tab_b = dict(tab_a)
    first = client.put(f"/api/v1/pages/{page_id}", headers=h, json={"content": policy_blocks(10, "A"), "expectedUpdatedAt": tab_a["updated_at"]})
    assert first.status_code == 200
    stale = client.put(f"/api/v1/pages/{page_id}", headers=h, json={"content": policy_blocks(2, "B"), "expectedUpdatedAt": tab_b["updated_at"]})
    assert stale.status_code == 409
    body = stale.get_json()["error"]
    assert body["code"] == "edit_conflict" and body["details"]["currentUpdatedAt"]
    current = client.get(f"/api/v1/pages/{page_id}", headers=h).get_json()["data"]
    assert len(current["content"]) == 10  # the newer save survived
    # A stale reviewer can't approve content she hasn't seen; nor can a stale status change.
    assert client.put(f"/api/v1/pages/{page_id}/review", headers=h, json={"expectedUpdatedAt": tab_b["updated_at"]}).status_code == 409
    assert client.put(f"/api/v1/pages/{page_id}/status", headers=h, json={"status": "draft", "expectedUpdatedAt": tab_b["updated_at"]}).status_code == 409
    # Older clients without the token keep working (backward compatible), and a bad token is a 422.
    assert client.put(f"/api/v1/pages/{page_id}", headers=h, json={"subtitle": "No token"}).status_code == 200
    assert client.put(f"/api/v1/pages/{page_id}", headers=h, json={"subtitle": "x", "expectedUpdatedAt": "yesterday"}).status_code == 422
    assert client.put(f"/api/v1/pages/{page_id}", headers=h, json={"subtitle": "x", "expectedUpdatedAt": current["updated_at"]}).status_code == 409


def test_every_successful_change_has_its_revision_and_permissions_hold(client, app, editor_token, no_permission_token):  # noqa: F811
    from app.models.page import PageRevision

    h = auth_headers(editor_token)
    page_id = _make_system_page(app, key="terms")
    before = PageRevision.query.filter_by(page_id=page_id).count()
    current = client.get(f"/api/v1/pages/{page_id}", headers=h).get_json()["data"]
    for i in range(3):
        current = client.put(f"/api/v1/pages/{page_id}", headers=h,
                             json={"content": policy_blocks(5 + i, "T"), "expectedUpdatedAt": current["updated_at"]}).get_json()["data"]
    status = client.put(f"/api/v1/pages/{page_id}/status", headers=h, json={"status": "draft", "expectedUpdatedAt": current["updated_at"]})
    assert status.status_code == 200 and status.get_json()["data"]["slug"] == current["slug"]  # fixed route unchanged
    # +1: the untracked starting version is recorded before the first change (Batch B).
    assert PageRevision.query.filter_by(page_id=page_id).count() == before + 5
    # Review alone writes no content revision.
    client.put(f"/api/v1/pages/{page_id}/review", headers=h, json={})
    assert PageRevision.query.filter_by(page_id=page_id).count() == before + 5
    nobody = auth_headers(no_permission_token)
    assert client.put(f"/api/v1/pages/{page_id}", headers=nobody, json={"subtitle": "x"}).status_code == 403
    assert client.put(f"/api/v1/pages/{page_id}/review", headers=nobody, json={}).status_code == 403
    assert client.delete(f"/api/v1/pages/{page_id}", headers=h).status_code == 409  # system page protected


def test_revisions_show_full_content_and_restore_through_a_normal_save(client, app, editor_token, no_permission_token):  # noqa: F811
    from app.extensions import db
    from app.models.page import PageRevision

    h = auth_headers(editor_token)
    page_id = _make_system_page(app, key="cookies")
    original = client.get(f"/api/v1/pages/{page_id}", headers=h).get_json()["data"]
    assert PageRevision.query.filter_by(page_id=page_id).count() == 0  # a seeded page with no history
    v1 = client.put(f"/api/v1/pages/{page_id}", headers=h, json={"content": policy_blocks(70, "Cookie"), "subtitle": "Long version",
                                                                  "expectedUpdatedAt": original["updated_at"]}).get_json()["data"]
    listing = client.get(f"/api/v1/pages/{page_id}/revisions", headers=h).get_json()["data"]
    assert [r["note"] for r in listing] == ["Updated", "Version before this change (recorded automatically)"]
    assert [r["block_count"] for r in listing] == [70, len(original["content"])] and listing[0]["status"] == "published"
    first = client.get(f"/api/v1/pages/{page_id}/revisions/{listing[1]['id']}", headers=h).get_json()["data"]
    assert first["data"]["content"] == original["content"] and first["data"]["subtitle"] == original["subtitle"]
    assert set(first["data"]) == {"title", "internal_name", "subtitle", "content", "hero_media_id", "seo", "effective_date", "status"}
    assert first["missing_media"] == {"hero": False, "ogImage": False, "blocks": []}
    # Restore = save the old fields through the normal update: a new revision, status and route untouched.
    restored = client.put(f"/api/v1/pages/{page_id}", headers=h, json={
        "content": first["data"]["content"], "subtitle": first["data"]["subtitle"], "expectedUpdatedAt": v1["updated_at"]}).get_json()["data"]
    assert restored["content"] == original["content"] and restored["status"] == "published" and restored["slug"] == original["slug"]
    notes = [r["note"] for r in client.get(f"/api/v1/pages/{page_id}/revisions", headers=h).get_json()["data"]]
    assert notes == ["Updated", "Updated", "Version before this change (recorded automatically)"]  # nothing deleted
    # Isolation and permissions.
    other_id = _make_system_page(app, key="terms")
    assert client.get(f"/api/v1/pages/{other_id}/revisions/{listing[0]['id']}", headers=h).status_code == 404
    assert client.get(f"/api/v1/pages/{page_id}/revisions/{listing[0]['id']}", headers=auth_headers(no_permission_token)).status_code == 403
    # A revision whose image has since been deleted says so.
    rev = db.session.get(PageRevision, listing[0]["id"])
    rev.data = {**rev.data, "hero_media_id": 999999, "content": rev.data["content"] + [{"type": "image", "media": {"id": 888888}}]}
    db.session.commit()
    gone = client.get(f"/api/v1/pages/{page_id}/revisions/{listing[0]['id']}", headers=h).get_json()["data"]["missing_media"]
    assert gone["hero"] is True and gone["blocks"] == [70]


def test_article_editor_gets_a_conflict_instead_of_overwriting(client, editor_token):  # noqa: F811
    """Batch B: the Article editor sends the version it loaded, like the page editor."""

    h = auth_headers(editor_token)
    author = client.post("/api/v1/authors", headers=h, json={"name": "Conflict Author", "role": "Writer"})
    author_slug = author.get_json()["data"]["slug"]
    created = client.post("/api/v1/articles", headers=h, json={"title": "Conflict Check", "authorSlug": author_slug,
                                                               "content": policy_blocks(12, "Art")}).get_json()["data"]
    slug = created["slug"]
    first = client.put(f"/api/v1/articles/{slug}", headers=h, json={"title": "Conflict Check", "authorSlug": author_slug,
                                                                    "content": policy_blocks(30, "Art"), "expectedUpdatedAt": created["updated_at"]})
    assert first.status_code == 200, first.get_json()
    stale = client.put(f"/api/v1/articles/{slug}", headers=h, json={"title": "Conflict Check", "authorSlug": author_slug,
                                                                    "content": policy_blocks(2, "Stale"), "expectedUpdatedAt": created["updated_at"]})
    assert stale.status_code == 409 and stale.get_json()["error"]["code"] == "edit_conflict"
    assert len(client.get(f"/api/v1/articles/{slug}", headers=h).get_json()["data"]["content"]) == 30
    # Without the token (older clients) saves still work.
    assert client.put(f"/api/v1/articles/{slug}", headers=h, json={"title": "Conflict Check", "authorSlug": author_slug,
                                                                   "content": policy_blocks(3, "Old")}).status_code == 200


def test_article_revisions_show_full_content_and_restore_through_a_normal_save(client, app, editor_token, no_permission_token):  # noqa: F811
    """Batch B4: article revision view and restore, mirroring pages."""
    from app.extensions import db
    from app.models.article import Article, ArticleRevision

    h = auth_headers(editor_token)
    author_slug = client.post("/api/v1/authors", headers=h, json={"name": "Revision Author", "role": "Writer"}).get_json()["data"]["slug"]
    created = client.post("/api/v1/articles", headers=h, json={"title": "Revision Viewer", "subtitle": "First", "authorSlug": author_slug,
                                                               "content": policy_blocks(40, "V1")}).get_json()["data"]
    slug = created["slug"]
    v2 = client.put(f"/api/v1/articles/{slug}", headers=h, json={"title": "Revision Viewer", "subtitle": "Second", "authorSlug": author_slug,
                                                                 "content": policy_blocks(3, "V2"), "expectedUpdatedAt": created["updated_at"]}).get_json()["data"]
    listing = client.get(f"/api/v1/articles/{slug}/revisions", headers=h).get_json()["data"]
    assert [r["note"] for r in listing] == ["Updated", "Created"]
    assert [r["blockCount"] for r in listing] == [3, 40] and listing[1]["status"] == "draft"
    first = client.get(f"/api/v1/articles/{slug}/revisions/{listing[1]['id']}", headers=h).get_json()["data"]
    assert len(first["data"]["content"]) == 40 and first["data"]["subtitle"] == "First"
    assert first["missingMedia"] == {"hero": False, "ogImage": False, "blocks": []}
    # Restore = the editor saves the old fields through the normal update: a new revision, nothing deleted.
    restored = client.put(f"/api/v1/articles/{slug}", headers=h, json={"title": "Revision Viewer", "subtitle": first["data"]["subtitle"],
                                                                       "authorSlug": author_slug, "content": first["data"]["content"],
                                                                       "expectedUpdatedAt": v2["updated_at"]})
    assert restored.status_code == 200 and len(restored.get_json()["data"]["content"]) == 40
    assert [r["note"] for r in client.get(f"/api/v1/articles/{slug}/revisions", headers=h).get_json()["data"]] == ["Updated", "Updated", "Created"]
    # An article with no snapshot of its current state gets one before the next change.
    article = Article.query.filter_by(slug=slug).first()
    ArticleRevision.query.filter_by(article_id=article.id).delete()
    db.session.commit()
    current = client.get(f"/api/v1/articles/{slug}", headers=h).get_json()["data"]
    client.put(f"/api/v1/articles/{slug}", headers=h, json={"title": "Revision Viewer", "authorSlug": author_slug,
                                                            "content": policy_blocks(2, "V4"), "expectedUpdatedAt": current["updated_at"]})
    notes = [r["note"] for r in client.get(f"/api/v1/articles/{slug}/revisions", headers=h).get_json()["data"]]
    assert notes == ["Updated", "Version before this change (recorded automatically)"]
    # Isolation and permissions.
    other = client.post("/api/v1/articles", headers=h, json={"title": "Other Article", "authorSlug": author_slug,
                                                             "content": policy_blocks(1, "O")}).get_json()["data"]
    rid = client.get(f"/api/v1/articles/{slug}/revisions", headers=h).get_json()["data"][0]["id"]
    assert client.get(f"/api/v1/articles/{other['slug']}/revisions/{rid}", headers=h).status_code == 404
    assert client.get(f"/api/v1/articles/{slug}/revisions/{rid}", headers=auth_headers(no_permission_token)).status_code == 403
    # A deleted image is reported.
    rev = db.session.get(ArticleRevision, rid)
    rev.data = {**rev.data, "hero_media": {"id": 999999}, "content": rev.data["content"] + [{"type": "image", "media": {"id": 888888}}]}
    db.session.commit()
    gone = client.get(f"/api/v1/articles/{slug}/revisions/{rid}", headers=h).get_json()["data"]["missingMedia"]
    assert gone["hero"] is True and gone["blocks"] == [2]


def test_version_check_locks_the_row_so_simultaneous_saves_cannot_both_win(client, app, editor_token):  # noqa: F811
    """Batch B checkpoint: the expected-version check and the update are one
    locked step (SELECT ... FOR UPDATE). Before, 8 simultaneous saves carrying
    the same version all succeeded against a real server; now exactly one does
    (scripted race, see WSF_PLATFORM_HARDENING_PROGRESS.md)."""
    from sqlalchemy import event

    from app.extensions import db

    h = auth_headers(editor_token)
    page_id = _make_system_page(app, key="privacy")
    loaded = client.get(f"/api/v1/pages/{page_id}", headers=h).get_json()["data"]
    seen = []
    listener = lambda conn, cursor, statement, *a: seen.append(statement)  # noqa: E731
    event.listen(db.engine, "before_cursor_execute", listener)
    try:
        assert client.put(f"/api/v1/pages/{page_id}", headers=h, json={"subtitle": "Locked", "expectedUpdatedAt": loaded["updated_at"]}).status_code == 200
        with_token = [s for s in seen if "FOR UPDATE" in s and "pages" in s]
        seen.clear()
        assert client.put(f"/api/v1/pages/{page_id}", headers=h, json={"subtitle": "No token"}).status_code == 200
        without_token = [s for s in seen if "FOR UPDATE" in s and "pages" in s]
    finally:
        event.remove(db.engine, "before_cursor_execute", listener)
    assert with_token and not without_token


def test_stale_person_and_author_saves_get_a_conflict(client, editor_token):  # noqa: F811
    """Batch B checkpoint: the People and Author editors send the version they loaded."""
    from tests.edit_conflict_helpers import assert_edit_conflict_protected

    h = auth_headers(editor_token)
    author = client.post("/api/v1/authors", headers=h, json={"name": "Conflict Bio", "role": "Writer"}).get_json()["data"]
    url = f"/api/v1/authors/{author['slug']}"
    assert_edit_conflict_protected(client, h, url, {"name": "Conflict Bio", "role": "Editor"}, {"name": "Conflict Bio", "role": "Stale"},
                                   author["updated_at"], lambda: client.get(url, headers=h).get_json()["data"]["author"]["role"])
    person = client.post("/api/v1/people", headers=h, json={"name": "Conflict Person", "shortBio": "One."})
    assert person.status_code == 201, person.get_json()
    person = person.get_json()["data"]
    url = f"/api/v1/people/{person['slug']}"
    assert_edit_conflict_protected(client, h, url, {"name": "Conflict Person", "shortBio": "First."}, {"name": "Conflict Person", "shortBio": "Stale."},
                                   person["updated_at"], lambda: client.get(url, headers=h).get_json()["data"]["short_bio"])


def test_public_page_shows_review_date_only_never_reviewer(client, app):
    """Hardening C4: the public payload carries the DATE of the last review
    (shown as "Last reviewed"), never the reviewer or a timestamp."""
    from datetime import datetime, timezone

    from app.extensions import db
    from app.models.page import Page
    from app.services.pages import seed_system_pages

    with app.app_context():
        seed_system_pages()
        page = Page.query.filter_by(key="privacy").first()
        public = client.get("/api/v1/pages/public/privacy").get_json()["data"]
        assert public["last_reviewed_on"] is None
        page.last_reviewed_at = datetime(2026, 12, 1, 15, 30, tzinfo=timezone.utc)
        db.session.commit()
    public = client.get("/api/v1/pages/public/privacy").get_json()["data"]
    assert public["last_reviewed_on"] == "2026-12-01"
    assert "last_reviewed_by" not in public and "last_reviewed_at" not in public and "updated_by" not in public
