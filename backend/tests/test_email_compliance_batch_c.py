"""Hardening Batch C3: postal-address visibility; transactional email never blocked."""
from unittest.mock import patch

from tests.test_account_privacy import _staff


def _set_address(app, value):
    from app.extensions import db
    from app.models.cms import SiteSetting
    from app.services.site_settings import get_site_identity_raw

    with app.app_context():
        current = dict(get_site_identity_raw())
        current["postal_address"] = value
        row = db.session.get(SiteSetting, "site_identity")
        if row is None:
            db.session.add(SiteSetting(key="site_identity", value=current))
        else:
            row.value = current
        db.session.commit()


def test_compliance_status_is_visible_to_newsletter_staff_only(client, app):
    admin, _ = _staff(app, "c3-admin@example.invalid", role="admin")
    res = client.get("/api/v1/newsletter/compliance", headers=admin)
    assert res.status_code == 200
    data = res.get_json()["data"]
    assert data["postalAddressSet"] is False and data["settingsPath"] == "/admin/settings#postal-address"
    assert "Do not send newsletter marketing" in data["message"]
    assert "password reset" in data["transactionalUnaffected"]
    assert any("newsletter" in w.lower() for w in data["marketingNeedsAddress"])
    overview = client.get("/api/v1/newsletter/overview", headers=admin).get_json()["data"]
    assert overview["compliance"]["postalAddressSet"] is False
    assert client.get("/api/v1/newsletter/compliance").status_code == 401
    from tests.test_guest_checkout import _member

    member, _ = _member(client, "c3-member@example.invalid")
    assert client.get("/api/v1/newsletter/compliance", headers=member).status_code == 403
    _set_address(app, "  PO Box 1,\n  Example Town  ")
    data = client.get("/api/v1/newsletter/compliance", headers=admin).get_json()["data"]
    assert data["postalAddressSet"] is True and "appears in every WSF email footer" in data["message"]
    # Whitespace-only is not an address.
    _set_address(app, "   ")
    assert client.get("/api/v1/newsletter/compliance", headers=admin).get_json()["data"]["postalAddressSet"] is False


def test_missing_address_never_blocks_transactional_email(app):
    from app.services.email import TRANSACTIONAL, build_message, send_email

    _set_address(app, "")
    with app.app_context():
        message = build_message("someone@example.invalid", "Reset your password", "Body", category=TRANSACTIONAL)
        text = message.get_body(preferencelist=("plain",)).get_content() if hasattr(message, "get_body") else str(message)
        assert "Privacy Policy" in text and "None" not in text
        with patch("app.services.email._send_console", return_value=True) as sent, \
                patch("app.services.email._send_smtp", return_value=True) as smtp:
            assert send_email("someone@example.invalid", "Reset", "Body", category=TRANSACTIONAL) is True
            assert sent.called or smtp.called


def test_optional_email_always_needs_an_unsubscribe_link(app):
    import pytest

    from app.services.email import OPTIONAL, build_message

    with app.app_context(), pytest.raises(ValueError):
        build_message("someone@example.invalid", "Reply", "Body", category=OPTIONAL)


def test_legal_audit_names_the_dependent_workflows(app):
    from app.services.legal_audit import implementation_facts

    _set_address(app, "")
    with app.app_context():
        text = " ".join(line for section, line in implementation_facts() if section == "Email")
    assert "NOT SET" in text and "Depends on the postal address" in text and "never blocked" in text
