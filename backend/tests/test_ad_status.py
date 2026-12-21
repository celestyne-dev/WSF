"""AdSense Phase 5 follow-up: GET /api/v1/ads/status, the site-wide switch an
open page re-checks so Studio's emergency switch reaches tabs that are
already open. FICTIONAL publisher ID; no Google request is made.

- Same answer for everyone: only {"active": bool}; no viewer, membership,
  publisher or unit detail; no cookie set; Authorization ignored.
- Cache-Control: no-store, so no cache can replay an old "on".
- The emergency switch, advertising off, or a missing publisher ID all
  answer active false at once (no server-side cache).
- A storage failure answers 503 (the browser treats it as off).
"""
from tests.conftest import auth_headers
from tests.test_ad_eligibility import PUB, _member, _save_ads


def _status(client, **kw):
    return client.get("/api/v1/ads/status", **kw)


def test_off_by_default_and_never_cached(client):
    res = _status(client)
    assert res.status_code == 200
    assert res.get_json()["data"] == {"active": False}
    assert res.headers["Cache-Control"] == "no-store"
    assert "Set-Cookie" not in res.headers


def test_on_then_emergency_off_is_seen_on_the_next_request(client, app):
    _save_ads(app, testMode=True)
    assert _status(client).get_json()["data"] == {"active": True}
    _save_ads(app, testMode=True, emergencyOff=True)
    assert _status(client).get_json()["data"] == {"active": False}
    _save_ads(app, testMode=True, emergencyOff=False)
    assert _status(client).get_json()["data"] == {"active": True}
    _save_ads(app, testMode=True, enabled=False)
    assert _status(client).get_json()["data"] == {"active": False}


def test_live_mode_answer_carries_no_ids(client, app):
    _save_ads(app, testMode=False, slots={"inArticle1": "1111111111"})
    res = _status(client)
    body = res.get_data(as_text=True)
    assert res.get_json()["data"] == {"active": True}
    assert PUB not in body and "1111111111" not in body


def test_same_answer_with_or_without_a_session(client, app):
    _save_ads(app, testMode=True)
    anon = _status(client).get_json()["data"]
    broken = _status(client, headers={"Authorization": "Bearer not-a-token"})
    assert broken.status_code == 200
    assert broken.get_json()["data"] == anon == {"active": True}


def test_circle_member_gets_the_same_answer(client, app):
    token, _, _ = _member(client, app)
    _save_ads(app, testMode=True, emergencyOff=True)
    res = _status(client, headers=auth_headers(token))
    assert res.get_json()["data"] == {"active": False}
    assert "Vary" not in res.headers or "Authorization" not in res.headers.get("Vary", "")


def test_storage_failure_answers_503_no_store(client, monkeypatch):
    import app.api.v1.ads as ads

    def boom():
        raise RuntimeError("fictional storage failure")

    monkeypatch.setattr(ads, "advertising_active", boom)
    res = _status(client)
    assert res.status_code == 503
    assert res.headers["Cache-Control"] == "no-store"
    assert "active" not in (res.get_json().get("data") or {})
