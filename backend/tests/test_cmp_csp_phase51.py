"""AdSense Phase 5.1: the Content Security Policy for Google's consent message.

FICTIONAL publisher ID; no Google request is made.

- With Google's consent message switched on, documents where the browser may
  load Google's tag allow exactly the hosts Google's message uses: its own
  origin, the Google Fonts stylesheet and font hosts, and the host of the
  logo uploaded in the AdSense message editor. No wildcard, no
  'unsafe-inline', nothing else changes.
- Studio, the API and pages whose URL may carry a secret keep the stricter
  policy (the browser never loads the tag there, or after arriving there).
- Switched off: none of these hosts anywhere.
- Independent of the advertising master switch.
"""
import re
from pathlib import Path

from tests.test_ad_eligibility import _article, _save_ads

FC = "https://fundingchoicesmessages.google.com"
CMP_HOSTS = {
    "script-src": [FC],
    "style-src": ["https://fonts.googleapis.com"],
    "font-src": ["https://fonts.gstatic.com"],
    "img-src": [FC, "https://lh3.googleusercontent.com"],
    "connect-src": [FC],
    "frame-src": [FC],
}
ALL_HOSTS = {h for hosts in CMP_HOSTS.values() for h in hosts}
PROTECTED = ["/admin", "/admin/settings", "/checkout/circle", "/purchases/access", "/recover-purchases",
             "/reset-password", "/verify-email", "/newsletter/confirm", "/newsletter/unsubscribe",
             "/account/deletion/cancel"]


def _policy(client, path):
    res = client.get(path)
    raw = res.headers.get("Content-Security-Policy-Report-Only") or res.headers.get("Content-Security-Policy") or ""
    out = {}
    for part in raw.split(";"):
        bits = part.strip().split()
        if bits:
            out[bits[0]] = [re.sub(r"'nonce-[^']+'", "'nonce'", b) for b in bits[1:]]
    return out


def _cmp(app, on):
    from app.extensions import db
    from app.services.ad_consent_settings import save_ad_consent_settings

    with app.app_context():
        save_ad_consent_settings({"googleCmpEnabled": on})
        db.session.commit()


def test_off_no_cmp_host_anywhere(client, app):
    slug = _article(app)
    _save_ads(app, enabled=False)  # publisher ID saved, advertising off
    for path in ["/", f"/{slug}", "/about", *PROTECTED]:
        policy = _policy(client, path)
        flat = " ".join(" ".join(v) for v in policy.values())
        assert not any(h in flat for h in ALL_HOSTS), path


def test_on_adds_exactly_the_message_hosts_on_public_documents(client, app):
    slug = _article(app)
    _save_ads(app, enabled=False)
    before = {p: _policy(client, p) for p in ("/", f"/{slug}", "/about", "/account", "/login")}
    _cmp(app, True)
    for path, old in before.items():
        new = _policy(client, path)
        assert set(new) == set(old), path
        for directive, sources in new.items():
            added = [s for s in sources if s not in old[directive]]
            assert added == [h for h in CMP_HOSTS.get(directive, []) if h not in old[directive]], (path, directive, added)
        flat = " ".join(" ".join(v) for v in new.values())
        assert "'unsafe-inline'" not in flat and "*" not in flat.replace("https://*.", "") and "https:" not in new["style-src"]


def test_on_protected_documents_keep_the_stricter_policy(client, app):
    _save_ads(app, enabled=False)
    _cmp(app, True)
    for path in PROTECTED:
        policy = _policy(client, path)
        flat = " ".join(" ".join(v) for v in policy.values())
        assert not any(h in flat for h in ALL_HOSTS), path
        assert policy["font-src"] == ["'self'"], path


def test_independent_of_the_advertising_switch(client, app):
    slug = _article(app)
    _save_ads(app, enabled=False, emergencyOff=True)
    _cmp(app, True)
    public = client.get("/api/v1/public/settings").get_json()["data"]
    assert public["adConsent"]["provider"] == "google" and "advertising" not in public
    assert "https://fonts.gstatic.com" in _policy(client, f"/{slug}")["font-src"]
    with app.app_context():
        from app.services.advertising_settings import advertising_active

        assert advertising_active() is False


def test_live_adsense_keeps_message_hosts_and_strict_script_policy(client, app):
    slug = _article(app)
    _save_ads(app, testMode=False, slots={"inArticle1": "1111111111"})
    _cmp(app, True)
    policy = _policy(client, f"/{slug}")
    assert "'strict-dynamic'" in policy["script-src"]
    assert "https://fonts.googleapis.com" in policy["style-src"] and "https://fonts.gstatic.com" in policy["font-src"]
    assert "'unsafe-inline'" not in policy["style-src"]


def test_sensitive_prefixes_mirror_the_browser_list():
    from app.services.security_headers import SENSITIVE_PATH_PREFIXES

    src = (Path(__file__).resolve().parents[2] / "frontend/src/utils/sensitivePaths.js").read_text()
    browser = re.search(r"SENSITIVE_PREFIXES = \[([^\]]*)\]", src).group(1)
    assert tuple(re.findall(r"'([^']+)'", browser)) == SENSITIVE_PATH_PREFIXES
