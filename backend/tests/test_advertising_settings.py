"""AdSense Phase 1: Studio -> Settings -> Advertising and /ads.txt
(app/services/advertising_settings.py). Configuration only: nothing here
may load an ad script, alter the CSP or reach the public settings payload."""
from tests.conftest import auth_headers
from tests.test_footer_cms import _register_with_role

ADMIN = {"email": "ads-admin@example.com", "password": "supersecret1", "first_name": "A", "last_name": "D"}
PUB = "ca-pub-1234567890123456"  # fictional


def _put(client, token, body):
    return client.put("/api/v1/admin/settings", json={"settings": {"advertising": body}}, headers=auth_headers(token))


def test_off_by_default_and_no_ads_txt(client, app):
    token = _register_with_role(client, app, ADMIN, "admin")
    data = client.get("/api/v1/admin/settings", headers=auth_headers(token)).get_json()["data"]["advertising"]
    assert data == {"enabled": False, "emergencyOff": False, "testMode": True, "publisherId": "",
                    "slots": {"inArticle1": "", "inArticle2": "", "sidebar": "", "listing": ""}}
    assert client.get("/ads.txt").status_code == 404
    with app.app_context():
        from app.services.advertising_settings import advertising_active

        assert advertising_active() is False


def test_publisher_id_serves_ads_txt_without_switching_ads_on(client, app):
    token = _register_with_role(client, app, ADMIN, "admin")
    res = _put(client, token, {"publisherId": "  pub-1234567890123456 "})
    assert res.status_code == 200
    saved = res.get_json()["data"]["advertising"]
    assert saved["publisherId"] == PUB and saved["enabled"] is False
    txt = client.get("/ads.txt")
    assert txt.status_code == 200
    assert txt.mimetype == "text/plain"
    assert txt.get_data(as_text=True) == "google.com, pub-1234567890123456, DIRECT, f08c47fec0942fa0\n"
    with app.app_context():
        from app.models.audit import AuditLog
        from app.services.advertising_settings import advertising_active

        assert advertising_active() is False
        assert AuditLog.query.filter_by(action="settings.update", entity_id="advertising").count() == 1
    # Clearing the ID removes ads.txt again.
    assert _put(client, token, {"publisherId": ""}).status_code == 200
    assert client.get("/ads.txt").status_code == 404


def test_active_needs_id_enabled_and_no_emergency_off(client, app):
    token = _register_with_role(client, app, ADMIN, "admin")
    assert _put(client, token, {"enabled": True}).status_code == 422  # no publisher ID yet
    assert _put(client, token, {"publisherId": PUB, "enabled": True}).status_code == 200
    with app.app_context():
        from app.services.advertising_settings import advertising_active

        assert advertising_active() is True
    assert _put(client, token, {"emergencyOff": True}).status_code == 200
    with app.app_context():
        from app.services.advertising_settings import advertising_active

        assert advertising_active() is False
    # The emergency switch never removes ads.txt.
    assert client.get("/ads.txt").status_code == 200


def test_only_bare_ids_and_booleans_are_accepted(client, app):
    token = _register_with_role(client, app, ADMIN, "admin")
    for bad in [{"publisherId": "ca-pub-123"}, {"publisherId": "<script>alert(1)</script>"},
                {"publisherId": "https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=" + PUB},
                {"publisherId": 1234567890123456}, {"enabled": "yes"}, {"testMode": 1},
                {"slots": {"inArticle1": "abc"}}, {"slots": {"inArticle1": "<ins class='adsbygoogle'>"}},
                {"slots": {"popup": "1234567890"}}, {"slots": "1234567890"}, {"autoAds": True}]:
        assert _put(client, token, bad).status_code == 422, bad
    ok = _put(client, token, {"slots": {"inArticle1": " 1234567890 ", "sidebar": ""}})
    assert ok.status_code == 200
    assert ok.get_json()["data"]["advertising"]["slots"]["inArticle1"] == "1234567890"


def test_non_admins_cannot_change_it(client):
    res = client.post("/api/v1/auth/register", json={"email": "ads-m@example.com", "password": "supersecret1",
                                                      "first_name": "M", "last_name": "M"})
    token = res.get_json()["data"]["access_token"]
    assert _put(client, token, {"publisherId": PUB}).status_code == 403
    assert client.get("/api/v1/admin/settings", headers=auth_headers(token)).status_code == 403


def test_nothing_reaches_public_pages_or_csp(client, app):
    token = _register_with_role(client, app, ADMIN, "admin")
    before = client.get("/about")
    csp_before = before.headers.get("Content-Security-Policy-Report-Only") or before.headers.get("Content-Security-Policy")
    assert _put(client, token, {"publisherId": PUB, "enabled": True, "slots": {"inArticle1": "1234567890"}}).status_code == 200
    public = client.get("/api/v1/public/settings").get_json()["data"]
    # Phase 3: once switched on, only a bare flag is published so browsers
    # know to ask /ads/eligibility; never the publisher ID or slot IDs.
    assert public["advertising"] == {"active": True, "testMode": True}
    assert "1234567890123456" not in str(public)
    assert "1234567890" not in str(public)
    after = client.get("/about")
    csp_after = after.headers.get("Content-Security-Policy-Report-Only") or after.headers.get("Content-Security-Policy")
    import re

    def strip_nonce(v):
        return re.sub(r"'nonce-[^']+'", "'nonce'", v or "")

    assert strip_nonce(csp_after) == strip_nonce(csp_before)
    for marker in ("googlesyndication", "adsbygoogle", "1234567890123456"):
        assert marker not in (csp_after or "")
        assert marker not in after.get_data(as_text=True)


def test_other_txt_names_still_404(client, app):
    token = _register_with_role(client, app, ADMIN, "admin")
    _put(client, token, {"publisherId": PUB})
    assert client.get("/app-ads.txt").status_code == 404
    assert client.get("/robots.txt").status_code == 200
