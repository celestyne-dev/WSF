"""Phase 5: editor-written topic disclaimers and the data processing
register (facts only; lawful basis is never asserted in code)."""
from app.extensions import db
from app.models.article import Article
from app.models.people import Author
from app.models.taxonomy import Topic
from tests.test_women_history import editor  # noqa: F401  (fixture)


def test_topic_disclaimer_is_saved_trimmed_and_shown_with_tagged_articles(client, app, editor):  # noqa: F811
    res = client.post("/api/v1/admin/taxonomy/topics", headers=editor,
                      json={"name": "Money Matters", "status": "published", "disclaimer": "  General information, not financial advice.  "})
    assert res.status_code == 201, res.get_json()
    topic_id = res.get_json()["data"]["id"]
    with app.app_context():
        topic = db.session.get(Topic, topic_id)
        assert topic.disclaimer == "General information, not financial advice."
        author = Author(name="D Author", slug="d-author")
        db.session.add(author)
        db.session.flush()
        article = Article(title="Budgeting", slug="budgeting", status="published", content=[], author_id=author.id)
        article.topics = [topic]
        db.session.add(article)
        db.session.commit()
    body = client.get("/api/v1/articles/budgeting").get_json()["data"]
    assert body["topics"][0]["disclaimer"] == "General information, not financial advice."
    cleared = client.put(f"/api/v1/admin/taxonomy/topics/{topic_id}", headers=editor, json={"disclaimer": "   "})
    assert cleared.status_code == 200
    with app.app_context():
        assert db.session.get(Topic, topic_id).disclaimer is None
    too_long = client.put(f"/api/v1/admin/taxonomy/topics/{topic_id}", headers=editor, json={"disclaimer": "x" * 1001})
    assert too_long.status_code == 422


def test_processing_register_uses_known_statuses_and_asserts_no_legal_basis():
    from app.services.legal_audit import DATA_PROCESSING_REGISTER

    assert {row["status"] for row in DATA_PROCESSING_REGISTER} <= {"active", "conditional", "needs production verification"}
    text = str(DATA_PROCESSING_REGISTER).lower()
    for claim in ("legitimate interest", "lawful basis:", "gdpr compliant", "certified"):
        assert claim not in text
