"""Phase 5: paid/sponsored/affiliate links keep rel="sponsored nofollow";
ordinary citations get no commercial label; unknown rel values are dropped."""
from app.services.content_blocks import _clean_inline_html


def test_sponsored_rel_is_kept_and_unknown_rel_is_dropped(app):
    with app.app_context():
        paid = _clean_inline_html('<a href="https://shop.example.com" rel="sponsored nofollow">Buy</a>')
        assert 'rel="sponsored nofollow"' in paid
        plain = _clean_inline_html('<a href="https://news.example.com">Source</a>')
        assert "rel=" not in plain and "sponsored" not in plain
        odd = _clean_inline_html('<a href="https://x.example.com" rel="me evil">X</a>')
        assert "rel=" not in odd and 'href="https://x.example.com"' in odd
        assert "onclick" not in _clean_inline_html('<a href="https://x.example.com" onclick="alert(1)">X</a>')


def test_paid_link_survives_saving_and_publishing_while_citations_stay_plain(client, app):
    """Round trip through the article API: the paid link keeps its label,
    the ordinary inline citation and the Sources list gain none."""
    from datetime import datetime, timezone

    from app.extensions import db
    from app.models.article import Article
    from app.models.people import Author

    with app.app_context():
        author = Author(name="Link Author", slug="link-author")
        db.session.add(author)
        db.session.flush()
        db.session.add(Article(title="Links", slug="links", status="published", content=[], author_id=author.id,
                               publish_date=datetime.now(timezone.utc)))
        db.session.commit()
    from tests.conftest import auth_headers
    from app.models.user import Role, User

    with app.app_context():
        u = User(email="links-editor@example.invalid", first_name="L", last_name="E", is_active=True)
        u.set_password("supersecret1")
        u.roles.append(Role.query.filter_by(name="editor").first())
        db.session.add(u)
        db.session.commit()
    token = client.post("/api/v1/auth/login", json={"email": "links-editor@example.invalid",
                                                    "password": "supersecret1"}).get_json()["data"]["access_token"]
    text = ('See <a href="https://shop.example.com/kit" rel="sponsored nofollow">this kit</a> and '
            '<a href="https://news.example.com/report">the report</a>.')
    res = client.put("/api/v1/articles/links", headers=auth_headers(token), json={
        "title": "Links", "authorSlug": "link-author", "status": "published",
        "content": [{"type": "paragraph", "text": text}],
        "sources": [{"title": "Official report", "url": "https://stats.example.org/report"}]})
    assert res.status_code == 200, res.get_json()
    public = client.get("/api/v1/articles/links").get_json()["data"]
    html = public["content"][0]["text"]
    assert '<a href="https://shop.example.com/kit" rel="sponsored nofollow">this kit</a>' in html
    assert '<a href="https://news.example.com/report">the report</a>' in html
    assert public["sources"][0]["url"] == "https://stats.example.org/report"
    assert "sponsored" not in str(public["sources"]) and "nofollow" not in str(public["sources"])
