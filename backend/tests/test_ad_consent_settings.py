"""AdSense Phase 2: Google Privacy & messaging (app/services/ad_consent_settings.py).

OFF by default; while off nothing reaches a browser (public settings, CSP).
It is a separate setting, so it can never change the publisher ID or /ads.txt.
"""
from tests.conftest import auth_headers
from tests.test_footer_cms import _register_with_role

ADMIN = {"email": "cmp-admin@example.com", "password": "supersecret1", "first_name": "C", "last_name": "M"}
PUB = "ca-pub-1234567890123456"  # fictional
ADS_TXT = "google.com, pub-1234567890123456, DIRECT, f08c47fec0942fa0\n"
CMP = "https://fundingchoicesmessages.google.com"


def _put(client, token, settings):
    return client.put("/api/v1/admin/settings", json={"settings": settings}, headers=auth_headers(token))


def _csp(client):
    res = client.get("/")
    return res.headers.get("Content-Security-Policy-Report-Only") or res.headers.get("Content-Security-Policy") or ""


def test_off_by_default_and_invisible(client, app):
    token = _register_with_role(client, app, ADMIN, "admin")
    data = client.get("/api/v1/admin/settings", headers=auth_headers(token)).get_json()["data"]
    assert data["ad_consent"] == {"googleCmpEnabled": False}
    public = client.get("/api/v1/public/settings").get_json()["data"]
    assert "adConsent" not in public and "advertising" not in public
    assert CMP not in _csp(client)


def test_needs_a_publisher_id(client, app):
    token = _register_with_role(client, app, ADMIN, "admin")
    res = _put(client, token, {"ad_consent": {"googleCmpEnabled": True}})
    assert res.status_code == 422
    assert _put(client, token, {"ad_consent": {"googleCmpEnabled": "yes"}}).status_code == 422
    assert _put(client, token, {"ad_consent": {"script": "x"}}).status_code == 422


def test_switching_on_publishes_tag_config_and_csp_only(client, app):
    token = _register_with_role(client, app, ADMIN, "admin")
    assert _put(client, token, {"advertising": {"publisherId": PUB}}).status_code == 200
    # Publisher ID alone: ads.txt yes, consent tag no.
    assert "adConsent" not in client.get("/api/v1/public/settings").get_json()["data"]
    assert CMP not in _csp(client)
    res = _put(client, token, {"ad_consent": {"googleCmpEnabled": True}})
    assert res.status_code == 200
    public = client.get("/api/v1/public/settings").get_json()["data"]
    assert public["adConsent"] == {"provider": "google", "publisherId": "pub-1234567890123456"}
    csp = _csp(client)
    for directive in ("script-src", "frame-src", "connect-src"):
        part = next(p for p in csp.split(";") if p.strip().startswith(directive))
        assert CMP in part
    # No ad-serving origin is added by the consent tag.
    assert "googlesyndication" not in csp and "doubleclick" not in csp
    with app.app_context():
        from app.models.audit import AuditLog
        from app.services.advertising_settings import advertising_active, get_advertising_settings

        assert advertising_active() is False
        assert get_advertising_settings()["enabled"] is False
        assert AuditLog.query.filter_by(action="settings.update", entity_id="ad_consent").count() == 1
    # Off again: gone from public settings and the CSP.
    assert _put(client, token, {"ad_consent": {"googleCmpEnabled": False}}).status_code == 200
    assert "adConsent" not in client.get("/api/v1/public/settings").get_json()["data"]
    assert CMP not in _csp(client)


def test_publisher_id_and_ads_txt_preserved(client, app):
    token = _register_with_role(client, app, ADMIN, "admin")
    assert _put(client, token, {"advertising": {"publisherId": PUB}}).status_code == 200
    before = client.get("/api/v1/admin/settings", headers=auth_headers(token)).get_json()["data"]["advertising"]
    for value in (True, False, True):
        assert _put(client, token, {"ad_consent": {"googleCmpEnabled": value}}).status_code == 200
        after = client.get("/api/v1/admin/settings", headers=auth_headers(token)).get_json()["data"]["advertising"]
        assert after == before
        txt = client.get("/ads.txt")
        assert txt.status_code == 200 and txt.get_data(as_text=True) == ADS_TXT
    # Saving advertising leaves the consent switch as it was.
    assert _put(client, token, {"advertising": {"testMode": True}}).status_code == 200
    data = client.get("/api/v1/admin/settings", headers=auth_headers(token)).get_json()["data"]
    assert data["ad_consent"] == {"googleCmpEnabled": True}
    assert data["advertising"]["publisherId"] == PUB
    # Clearing the publisher ID makes the tag inert even though the switch is on.
    assert _put(client, token, {"advertising": {"publisherId": ""}}).status_code == 200
    assert "adConsent" not in client.get("/api/v1/public/settings").get_json()["data"]
    assert CMP not in _csp(client)


def test_consent_tag_never_touches_commerce_switches(client, app):
    token = _register_with_role(client, app, ADMIN, "admin")
    with app.app_context():
        from app.services.commerce_activation import FLAGS, is_enabled

        before = {f: is_enabled(f) for f in FLAGS}
    assert _put(client, token, {"advertising": {"publisherId": PUB}, "ad_consent": {"googleCmpEnabled": True}}).status_code == 200
    with app.app_context():
        from app.services.commerce_activation import FLAGS, is_enabled

        assert {f: is_enabled(f) for f in FLAGS} == before


def test_inventory_lists_the_consent_tag_as_configurable(client, app):
    from app.services.legal_audit import TECHNOLOGY_INVENTORY

    entry = next(t for t in TECHNOLOGY_INVENTORY if t["name"].startswith("Google Privacy & messaging"))
    assert entry["configKey"] == "googleCmp" and entry["activation"] and entry["withdrawal"]
    with app.app_context():
        from app.services.legal_audit import configurable_status

        assert ("Google Privacy & messaging (certified consent message)", False) in configurable_status()
