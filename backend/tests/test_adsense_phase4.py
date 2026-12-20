"""AdSense Phase 4: what the server publishes for ad units, and the Content
Security Policy, in test mode and live mode.

FICTIONAL publisher and unit IDs. No Google request is made by these tests
(or by the server, ever): they check the public payload and response
headers only.

- Test mode (the default, and the production state): public settings carry
  {active, testMode} only; no publisher ID, no unit ID, no CSP change.
- Live mode (advertising on AND test mode off): the publisher ID and the
  three active placements' unit IDs are published, and ad-capable public
  documents get Google's strict AdSense CSP (nonce + 'strict-dynamic').
  Studio, account, sign-in, checkout and purchase-access documents never do.
"""
import re

import pytest

from tests.conftest import auth_headers
from tests.test_ad_eligibility import PUB, _article, _check, _member, _save_ads

SLOTS = {"inArticle1": "1111111111", "inArticle2": "2222222222", "sidebar": "3333333333", "listing": "4444444444"}


def _csp(res):
    return res.headers.get("Content-Security-Policy-Report-Only") or res.headers.get("Content-Security-Policy") or ""


def _directive(csp, name):
    for part in csp.split(";"):
        bits = part.strip().split()
        if bits and bits[0] == name:
            return bits[1:]
    return None


def _no_nonce(value):
    return re.sub(r"'nonce-[^']+'", "'nonce'", value or "")


def _public(client):
    return client.get("/api/v1/public/settings").get_json()["data"]


# --- Test mode: nothing reaches Google, nothing is published --------------------------------

def test_test_mode_publishes_flag_only_and_keeps_csp(client, app):
    slug = _article(app)
    before = {path: _no_nonce(_csp(client.get(path))) for path in ("/", f"/{slug}", "/about")}
    _save_ads(app, testMode=True, slots=SLOTS)
    assert _public(client)["advertising"] == {"active": True, "testMode": True}
    for path, csp in before.items():
        res = client.get(path)
        assert _no_nonce(_csp(res)) == csp, path
        body = res.get_data(as_text=True)
        assert "1234567890123456" not in body and "1111111111" not in body
        assert "strict-dynamic" not in _csp(res)
    # The eligibility answer tells the browser to simulate.
    assert _check(client, slug)["testMode"] is True


def test_off_and_emergency_publish_nothing_and_keep_csp(client, app):
    slug = _article(app)
    baseline = _no_nonce(_csp(client.get(f"/{slug}")))
    _save_ads(app, testMode=False, slots=SLOTS, enabled=False)
    assert "advertising" not in _public(client)
    assert _no_nonce(_csp(client.get(f"/{slug}"))) == baseline
    _save_ads(app, testMode=False, slots=SLOTS, emergencyOff=True)
    assert "advertising" not in _public(client)
    assert _no_nonce(_csp(client.get(f"/{slug}"))) == baseline
    assert _check(client, slug)["reason"] == "emergency_off"


# --- Live mode ---------------------------------------------------------------------------------

def test_live_mode_publishes_publisher_and_active_units_only(client, app):
    _save_ads(app, testMode=False, slots=SLOTS)
    adv = _public(client)["advertising"]
    assert adv == {"active": True, "testMode": False, "publisherId": PUB,
                   "slots": {"inArticle1": "1111111111", "inArticle2": "2222222222", "sidebar": "3333333333"}}
    # The listing unit stays a saved setting only (inactive in Phase 4).
    assert "4444444444" not in str(_public(client))
    with app.app_context():
        from app.services.advertising_settings import get_advertising_settings

        assert get_advertising_settings()["slots"]["listing"] == "4444444444"


def test_live_mode_missing_unit_ids_are_published_empty(client, app):
    _save_ads(app, testMode=False)
    assert _public(client)["advertising"]["slots"] == {"inArticle1": "", "inArticle2": "", "sidebar": ""}


def test_live_mode_strict_csp_on_ad_capable_documents(client, app):
    slug = _article(app)
    _save_ads(app, testMode=False, slots=SLOTS)
    for path in ("/", f"/{slug}", "/about", "/topics"):
        res = client.get(path)
        csp = _csp(res)
        script = _directive(csp, "script-src")
        nonce = re.search(r"'nonce-([^']+)'", " ".join(script)).group(1)
        assert script == [f"'nonce-{nonce}'", "'strict-dynamic'", "'unsafe-eval'", "'unsafe-inline'", "https:"], path
        assert "http:" not in script and "*" not in csp.split()
        for name in ("frame-src", "img-src", "connect-src"):
            assert "https:" in _directive(csp, name), (path, name)
            assert "http:" not in _directive(csp, name)
        # Unchanged guards.
        assert _directive(csp, "object-src") == ["'none'"]
        assert _directive(csp, "frame-ancestors") == ["'none'"]
        assert _directive(csp, "form-action") == ["'self'"]
        assert _directive(csp, "base-uri") == ["'self'"]
        assert _directive(csp, "default-src") == ["'self'"]
        # Every script tag carries this response's nonce, so WSF's bundle loads.
        body = res.get_data(as_text=True)
        # Executable scripts carry the nonce; JSON data blocks never execute
        # and are served exactly as built.
        tags = [t for t in re.findall(r"<script\b[^>]*>", body) if "application/json" not in t and "ld+json" not in t]
        assert tags, path
        assert all(f'nonce="{nonce}"' in tag for tag in tags), (path, tags)
        assert f'<meta name="csp-nonce" content="{nonce}">' in body


@pytest.mark.parametrize("path", ["/admin", "/admin/settings", "/account", "/login", "/register",
                                  "/checkout/fictional", "/purchases/access", "/reset-password/abc",
                                  "/recover-purchases", "/newsletter/unsubscribe"])
def test_live_mode_never_relaxes_private_documents(client, app, path):
    before = _no_nonce(_csp(client.get(path)))
    _save_ads(app, testMode=False, slots=SLOTS)
    after = _csp(client.get(path))
    assert "strict-dynamic" not in after and "unsafe-eval" not in after
    assert _no_nonce(after) == before


def test_api_responses_get_no_csp_change(client, app):
    _save_ads(app, testMode=False, slots=SLOTS)
    res = client.get("/api/v1/public/settings")
    assert "strict-dynamic" not in _csp(res)


def test_back_to_test_mode_restores_everything(client, app):
    slug = _article(app)
    baseline = _no_nonce(_csp(client.get(f"/{slug}")))
    _save_ads(app, testMode=False, slots=SLOTS)
    assert "strict-dynamic" in _csp(client.get(f"/{slug}"))
    _save_ads(app, testMode=True)
    assert _no_nonce(_csp(client.get(f"/{slug}"))) == baseline
    assert _public(client)["advertising"] == {"active": True, "testMode": True}


def test_nonce_differs_per_response(client, app):
    _save_ads(app, testMode=False, slots=SLOTS)
    nonces = {re.search(r"'nonce-([^']+)'", _csp(client.get("/"))).group(1) for _ in range(3)}
    assert len(nonces) == 3


# --- Member protection and payload privacy in live mode ---------------------------------------

def test_live_mode_member_still_ad_free_and_payload_identical(client, app):
    slug = _article(app)
    _save_ads(app, testMode=False, slots=SLOTS)
    token, _, _ = _member(client, app, "yearly")
    assert _check(client, slug, token)["reason"] == "ad_free_member"
    assert _check(client, slug)["eligible"] is True
    anon = client.get("/api/v1/public/settings").get_json()["data"]
    member = client.get("/api/v1/public/settings", headers=auth_headers(token)).get_json()["data"]
    assert anon == member


def test_live_mode_sponsored_and_excluded_never_eligible(client, app):
    sponsored = _article(app, is_sponsored=True)
    excluded = _article(app, ads_excluded=True)
    _save_ads(app, testMode=False, slots=SLOTS)
    assert _check(client, sponsored)["reason"] == "sponsored"
    assert _check(client, excluded)["reason"] == "editor_excluded"


def test_publisher_id_never_in_server_code():
    """The owner's real publisher ID lives in Studio only: no publisher ID of
    any kind (ca-pub- and 16 digits) is written into the server code."""
    import pathlib
    import re

    root = pathlib.Path(__file__).resolve().parents[1] / "app"
    pattern = re.compile(r"(ca-)?pub-[0-9]{16}")
    for path in root.rglob("*.py"):
        assert not pattern.search(path.read_text()), path


def test_strict_nonce_pass_never_rewrites_json_data_blocks():
    from app.services.security_headers import _nonce_tags

    data = '{"t":"<script src=x>alert(1)<\\/script> <link rel=\\"modulepreload\\">"}'
    html = ('<head><link rel="modulepreload" href="/a.js"><link rel="stylesheet" href="/s.css">'
            f'<script type="application/json" data-wsf-bootstrap="article">{data}</script>'
            '<script type="module" crossorigin src="/assets/i.js"></script></head>')
    out = _nonce_tags(html, "N0NCE")
    assert f'data-wsf-bootstrap="article">{data}</script>' in out
    assert '<script nonce="N0NCE" type="module" crossorigin src="/assets/i.js">' in out
    assert '<link nonce="N0NCE" rel="modulepreload" href="/a.js">' in out
    assert '<link rel="stylesheet" href="/s.css">' in out
    assert _nonce_tags(out, "OTHER") == out  # already-nonced tags are left alone
