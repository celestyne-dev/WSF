"""Phase 10: a person who registers from a course page gets back to it after
confirming their email. Only an internal /learning/<slug> path is carried,
in the emailed link as ?next= (never an arbitrary URL)."""
from unittest.mock import patch

import pytest

BASE = {"first_name": "Nia", "last_name": "New", "password": "supersecret1", "age_confirmed": True}


def _register(client, email, return_to):
    links = []

    def fake(to, subject, text_body, *a, **k):
        links.append(text_body)
        return True

    with patch("app.services.email.send_email", side_effect=fake):
        res = client.post("/api/v1/auth/register", json={**BASE, "email": email, "returnTo": return_to})
    assert res.status_code == 201, res.get_json()
    return next(t for t in links if "/verify-email/" in t)


def test_course_return_rides_in_the_verification_link(client):
    body = _register(client, "ret1@example.com", "/learning/leading-teams?enroll=1")
    assert "?next=%2Flearning%2Fleading-teams%3Fenroll%3D1" in body


@pytest.mark.parametrize("unsafe", ["https://evil.example/learning/x", "//evil.example", "/account/settings",
                                    "/learning/x?enroll=1&next=//evil", "/learning/../admin", "javascript:alert(1)"])
def test_anything_else_is_dropped(client, unsafe):
    body = _register(client, f"ret-{abs(hash(unsafe))}@example.com", unsafe)
    assert "?next=" not in body


def test_safe_learning_return_unit():
    from app.services.email_verification import safe_learning_return

    assert safe_learning_return("/learning/a-course") == "/learning/a-course"
    assert safe_learning_return("/learning/a-course?enroll=1") == "/learning/a-course?enroll=1"
    assert safe_learning_return("/learning/A") is None and safe_learning_return(None) is None
