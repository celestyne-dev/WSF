"""Phase 7: catalogue cards show level and certificate availability, from
real program data only, identically in React and the server first paint."""
from tests.conftest import auth_headers
from tests.test_learning_cms import _base_payload, editor_token, instructor_slug  # noqa: F401


def test_catalogue_items_carry_certificate_availability(client, editor_token, instructor_slug):  # noqa: F811
    h = auth_headers(editor_token)
    for title, cert in (("With certificate", True), ("Without certificate", False)):
        payload = _base_payload(instructor_slug, title=title, certificateEnabled=cert, registrationRequired=False)
        pid = client.post("/api/v1/learning/admin/programs", json=payload, headers=h).get_json()["data"]["id"]
        client.patch(f"/api/v1/learning/admin/programs/{pid}", json=dict(payload, status="published"), headers=h)
    items = {i["title"]: i for i in client.get("/api/v1/learning").get_json()["data"]}
    assert items["With certificate"]["certificateAvailable"] is True
    assert items["Without certificate"]["certificateAvailable"] is False


def test_first_paint_card_matches_react_facts_line():
    from app.services.first_paint import learning_card

    html = learning_card({"slug": "c", "title": "Course", "difficulty_level": "beginner", "certificateAvailable": True})
    assert '<p class="mt-1 text-xs text-charcoal-600">Beginner · Certificate</p>' in html
    plain = learning_card({"slug": "c", "title": "Course"})
    assert "Certificate" not in plain and "Beginner" not in plain
    card = open(__file__.replace("backend/tests/test_learning_catalogue_phase7.py", "frontend/src/components/cards/LearningProgramCard.jsx")).read()
    assert 'className="mt-1 text-xs text-charcoal-600"' in card and "'Certificate'" in card
