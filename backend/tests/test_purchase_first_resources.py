"""Purchase-first checkout for premium Resources (regression for logged-out
"Buy" going to /register although guest checkout is ON).

Root cause: per-Resource `checkout_mode`. Migration d2e8b4c6f0a1 left every
pre-existing Resource on "account", and a Resource switched to premium later
kept the "account" value every non-premium Resource is forced to hold.
`guestCheckout` was therefore false and ResourceDetailPage showed the
account-required "Buy" (a link to /register).

FICTIONAL data only; Paystack and email are mocked — nothing here proves
real Paystack USD processing or settlement.
"""
import re
import uuid
from datetime import date
from unittest.mock import patch

import pytest

from app.extensions import db
from tests.conftest import auth_headers

EMAIL = "pf-guest@example.invalid"
BUYER = {"email": "pf-buyer@example.invalid", "password": "supersecret1", "first_name": "Fictional",
         "last_name": "Buyer", "country_code": "US"}


@pytest.fixture()
def protected_root(app, tmp_path):
    app.config["PROTECTED_MEDIA_ROOT"] = str(tmp_path)
    return tmp_path


@pytest.fixture()
def sent():
    box = []
    with patch("app.services.purchase_delivery.send_email",
               side_effect=lambda to, subject, body, *a, **k: box.append((to, subject, body)) or True):
        yield box


@pytest.fixture()
def usd_only(app, protected_root):
    from app.services.payment_settings import save_payment_settings

    app.config.update(PAYSTACK_ENABLED=True, PAYSTACK_SECRET_KEY="sk_test_fictional",
                      PAYSTACK_ALLOWED_CURRENCIES=["KES", "USD"])
    with app.app_context():
        save_payment_settings({"defaultCurrency": "USD", "enabledCurrencies": ["USD"], "providers": {"paystack": {
            "enabled": True, "methods": {"card": True, "google_pay": False, "apple_pay": False, "mobile_money": False}}}})
        db.session.commit()
    return protected_root


def _legacy_resource(app, root, *, mode="account", access_type="premium"):
    """Shaped like a production premium Resource created before guest checkout."""
    from app.models.resource import Resource, ResourcePrice

    filename = f"{uuid.uuid4().hex}.pdf"
    (root / filename).write_bytes(b"%PDF-1.4 fictional playbook")
    slug = f"fictional-playbook-{uuid.uuid4().hex[:6]}"
    with app.app_context():
        r = Resource(slug=slug, name="Fictional Leadership Playbook", access_type=access_type, checkout_mode=mode,
                     protected_file_path=filename, protected_original_filename="playbook.pdf", status="published",
                     published_date=date.today(), description=[], price=1500, currency="KES")
        r.prices.append(ResourcePrice(currency="KES", amount_minor=150000, enabled=False))
        r.prices.append(ResourcePrice(currency="USD", amount_minor=1500, enabled=True))
        db.session.add(r)
        db.session.commit()
    return slug


def _set_guest_switch(app, enabled):
    from app.services.guest_checkout import save_checkout_settings

    with app.app_context():
        save_checkout_settings({"guestCheckoutEnabled": enabled})
        db.session.commit()


def _backfill(app, *slugs, apply=True):
    args = ["resources-guest-checkout-backfill", *(["--apply"] if apply else [])]
    for slug in slugs:
        args += ["--slug", slug]
    return app.test_cli_runner().invoke(args=args)


def _init(**kwargs):
    return {"authorization_url": "https://checkout.paystack.com/fictional", "access_code": "x",
            "reference": kwargs["reference"]}


def _guest_start(client, slug, **body):
    payload = {"email": EMAIL, "termsAccepted": True, "ageConfirmed": True, **body}
    with patch("app.services.resource_payments.initialize_transaction", side_effect=_init) as init:
        return client.post(f"/api/v1/checkout/resources/{slug}", json=payload), init


def _payment(app, reference):
    from app.models.resource import ResourcePayment

    with app.app_context():
        p = ResourcePayment.query.filter_by(reference=reference).one()
        return {"amount": p.amount_subunits, "currency": p.currency, "email": p.customer_email}


def _provider(app, reference, status="success", **overrides):
    p = _payment(app, reference)
    result = {"status": status, "amount": p["amount"], "currency": p["currency"], "customer_email": p["email"],
              "provider_transaction_id": uuid.uuid4().hex[:12], "channel": "card",
              "paid_at": "2026-12-14T10:00:00.000Z", "gateway_response": "Successful", "reference": reference}
    result.update(overrides)
    return result


def _poll(client, reference, result):
    with patch("app.services.resource_payments.verify_transaction", return_value=result):
        return client.get(f"/api/v1/checkout/payments/{reference}").get_json()["data"]


def _access_token(sent):
    return re.search(r"/purchases/access#(\S+)", sent[-1][2]).group(1)


def _purchases(app, reference):
    from app.models.resource import ResourcePurchase

    with app.app_context():
        return ResourcePurchase.query.filter_by(payment_reference=reference).count()


# --- the regression and its fix ---------------------------------------------------------------------

def test_legacy_account_mode_was_the_cause_and_backfill_opens_guest_checkout(client, app, usd_only):
    slug = _legacy_resource(app, usd_only)
    # Before: guest checkout ON globally, yet this Resource requires an account.
    assert client.get(f"/api/v1/resources/{slug}").get_json()["data"]["guestCheckout"] is False
    res, init = _guest_start(client, slug)
    assert res.status_code in (403, 404, 422) and not init.called
    # Dry run lists it and changes nothing.
    out = _backfill(app, apply=False).output
    assert "DRY RUN" in out and slug in out and "Global guest checkout: ON" in out
    assert client.get(f"/api/v1/resources/{slug}").get_json()["data"]["guestCheckout"] is False
    # Apply: purchase-first; rerun is a no-op.
    assert "Switched 1" in _backfill(app).output
    assert "nothing to change" in _backfill(app).output
    data = client.get(f"/api/v1/resources/{slug}").get_json()["data"]
    assert data["guestCheckout"] is True
    assert data["name"] == "Fictional Leadership Playbook" and data["prices"][0]["formatted"] == "$15.00"


def test_backfill_touches_only_premium_account_resources(client, app, usd_only):
    from app.models.resource import Resource

    premium = _legacy_resource(app, usd_only)
    free = _legacy_resource(app, usd_only, access_type="direct_download")
    other = _legacy_resource(app, usd_only)
    _backfill(app, premium)  # --slug limits the run
    with app.app_context():
        modes = {r.slug: r.checkout_mode for r in Resource.query.filter(Resource.slug.in_([premium, free, other]))}
    assert modes == {premium: "guest", free: "account", other: "account"}


def test_switching_a_resource_to_premium_defaults_to_guest_checkout(client, app, usd_only):
    from tests.test_usd_only_pricing import ADMIN, _register

    admin = _register(client, app, ADMIN, "super_admin")
    slug = _legacy_resource(app, usd_only, access_type="direct_download")
    with app.app_context():
        from app.models.resource import Resource

        path = Resource.query.filter_by(slug=slug).one().protected_file_path
    body = {"name": "Fictional Leadership Playbook", "accessType": "premium", "status": "published",
            "protectedFilePath": path, "description": [{"type": "paragraph", "text": "Fictional."}],
            "prices": [{"currency": "USD", "amount": "15", "enabled": True}]}
    resp = client.put(f"/api/v1/resources/{slug}", json=body, headers=auth_headers(admin))
    assert resp.status_code == 200, resp.get_json()
    assert client.get(f"/api/v1/resources/{slug}").get_json()["data"]["guestCheckout"] is True
    # An explicit admin choice is still honoured.
    resp = client.put(f"/api/v1/resources/{slug}", json={**body, "checkoutMode": "account"}, headers=auth_headers(admin))
    assert resp.status_code == 200
    assert client.get(f"/api/v1/resources/{slug}").get_json()["data"]["guestCheckout"] is False


def test_global_switch_off_keeps_account_required(client, app, usd_only):
    slug = _legacy_resource(app, usd_only, mode="guest")
    _set_guest_switch(app, False)
    assert client.get(f"/api/v1/resources/{slug}").get_json()["data"]["guestCheckout"] is False
    res, init = _guest_start(client, slug)
    assert res.status_code in (403, 404, 422) and not init.called


# --- the purchase-first journey ---------------------------------------------------------------------

def test_guest_purchase_end_to_end_without_an_account(client, app, usd_only, sent):
    from app.models.user import User

    slug = _legacy_resource(app, usd_only)
    _backfill(app)
    res, init = _guest_start(client, slug)  # email only; name optional; no password
    assert res.status_code == 201, res.get_json()
    reference = res.get_json()["data"]["reference"]
    kwargs = init.call_args.kwargs
    assert (kwargs["amount_subunits"], kwargs["currency"], kwargs["reference"]) == (1500, "USD", reference)
    assert _payment(app, reference) == {"amount": 1500, "currency": "USD", "email": EMAIL}
    with app.app_context():
        assert User.query.filter_by(email=EMAIL).count() == 0  # no account was created
    # The Paystack redirect alone grants nothing: only a server-verified result does.
    assert client.post(f"/api/v1/checkout/payments/{reference}/download").status_code in (404, 409)
    body = _poll(client, reference, _provider(app, reference))
    assert body["state"] == "paid" and body["order"]["downloadAvailable"] is True
    # Immediate access in the purchasing browser.
    url = client.post(f"/api/v1/checkout/payments/{reference}/download").get_json()["data"]["downloadUrl"]
    file = client.get(url)
    assert file.status_code == 200 and file.data.startswith(b"%PDF")
    assert "/uploads/" not in url and "protected" not in url  # no protected path is exposed
    # Confirmation email with a secure access link, sent once.
    assert len(sent) == 1 and sent[0][0] == EMAIL and "/purchases/access#" in sent[0][2]
    other = app.test_client()
    assert len(other.post("/api/v1/purchases/access", json={"token": _access_token(sent)}).get_json()["data"]["purchases"]) == 1
    # Duplicate callbacks / webhook replays create nothing more.
    for _ in range(2):
        assert _poll(client, reference, _provider(app, reference))["state"] == "paid"
    assert _purchases(app, reference) == 1 and len(sent) == 1


def test_recovery_and_optional_verified_account_linking(client, app, usd_only, sent):
    from datetime import datetime, timezone

    from app.models.user import User

    slug = _legacy_resource(app, usd_only)
    _backfill(app)
    reference = _guest_start(client, slug)[0].get_json()["data"]["reference"]
    _poll(client, reference, _provider(app, reference))
    # Recovery by email (uniform response) sends a fresh access link.
    assert client.post("/api/v1/purchases/recover", json={"email": EMAIL}).status_code == 200
    token = _access_token(sent)
    assert client.post("/api/v1/purchases/access", json={"token": token}).get_json()["data"]["purpose"] == "recovery"
    # Optional account afterwards; linking needs verified ownership of the email.
    client.post("/api/v1/auth/register", json={"email": EMAIL, "password": "supersecret1", "first_name": "F",
                                                "last_name": "G"})
    login = client.post("/api/v1/auth/login", json={"email": EMAIL, "password": "supersecret1"}).get_json()["data"]
    headers = auth_headers(login["access_token"])
    user = User.query.filter_by(email=EMAIL).one()  # same session as test_guest_checkout's claim test
    user.email_verified_at = None
    db.session.commit()
    assert client.post("/api/v1/purchases/claim", json={"token": token}, headers=headers).status_code == 403
    user.email_verified_at = datetime.now(timezone.utc)
    db.session.commit()
    res = client.post("/api/v1/purchases/claim", json={"token": token}, headers=headers)
    assert res.status_code == 200 and len(res.get_json()["data"]["claimed"]) == 1
    assert client.post(f"/api/v1/resources/{slug}/access", headers=headers).status_code == 200


@pytest.mark.parametrize("status", ["failed", "abandoned"])
def test_failed_or_abandoned_payment_grants_nothing(client, app, usd_only, sent, status):
    slug = _legacy_resource(app, usd_only)
    _backfill(app)
    reference = _guest_start(client, slug)[0].get_json()["data"]["reference"]
    assert _poll(client, reference, _provider(app, reference, status=status))["state"] != "paid"
    assert _purchases(app, reference) == 0 and sent == []
    assert client.post(f"/api/v1/checkout/payments/{reference}/download").status_code in (404, 409)


def test_mismatched_amount_or_currency_grants_nothing(client, app, usd_only, sent):
    slug = _legacy_resource(app, usd_only)
    _backfill(app)
    reference = _guest_start(client, slug)[0].get_json()["data"]["reference"]
    assert _poll(client, reference, _provider(app, reference, amount=150000, currency="KES"))["state"] != "paid"
    assert _purchases(app, reference) == 0 and sent == []


# --- existing journeys unchanged ---------------------------------------------------------------------

def test_authenticated_checkout_is_unchanged(client, app, usd_only):
    from tests.test_usd_only_pricing import _register

    token = _register(client, app, BUYER)
    for mode in ("account", "guest"):
        slug = _legacy_resource(app, usd_only, mode=mode)
        with patch("app.services.resource_payments.initialize_transaction", side_effect=_init) as init:
            res = client.post(f"/api/v1/resources/{slug}/checkout", json={}, headers=auth_headers(token))
        assert res.status_code in (200, 201), res.get_json()
        assert (init.call_args.kwargs["amount_subunits"], init.call_args.kwargs["currency"]) == (1500, "USD")


def test_historical_kes_purchase_keeps_access_after_backfill(client, app, usd_only):
    from app.models.resource import Resource, ResourcePayment, ResourcePurchase
    from app.models.user import User
    from tests.test_usd_only_pricing import _register

    token = _register(client, app, BUYER)
    slug = _legacy_resource(app, usd_only)
    reference = f"fictional-kes-{uuid.uuid4().hex[:8]}"
    with app.app_context():
        user = User.query.filter_by(email=BUYER["email"]).one()
        resource = Resource.query.filter_by(slug=slug).one()
        db.session.add(ResourcePayment(reference=reference, user_id=user.id, resource_id=resource.id,
                                       amount_subunits=150000, currency="KES", customer_email=BUYER["email"],
                                       status="consumed"))
        db.session.add(ResourcePurchase(user_id=user.id, resource_id=resource.id, status="active",
                                        payment_reference=reference))
        db.session.commit()
    _backfill(app)
    assert client.post(f"/api/v1/resources/{slug}/access", headers=auth_headers(token)).status_code == 200
    with app.app_context():
        pay = ResourcePayment.query.filter_by(reference=reference).one()
        purchase = ResourcePurchase.query.filter_by(payment_reference=reference).one()
        assert (pay.amount_subunits, pay.currency, pay.status, pay.checkout_mode) == (150000, "KES", "consumed", "account")
        assert (purchase.status, purchase.checkout_mode) == ("active", "account")


def test_circle_checkout_still_requires_an_account(client, app, usd_only):
    from app.models.circle import CirclePlan, CirclePlanPrice

    with app.app_context():
        plan = CirclePlan(slug="fictional-circle-monthly", name="Fictional Circle", billing_interval="monthly",
                          price=0, currency="USD", status="active")
        plan.prices.append(CirclePlanPrice(currency="USD", amount_minor=1900, enabled=True))
        db.session.add(plan)
        db.session.commit()
    assert client.post("/api/v1/circle/plans/fictional-circle-monthly/checkout", json={}).status_code == 401


def test_advanced_commerce_switches_stay_off(client, app, usd_only):
    from app.services.commerce_activation import FLAGS, get_activation

    _legacy_resource(app, usd_only)
    _backfill(app)
    with app.app_context():
        assert len(FLAGS) == 10 and get_activation() == {flag: False for flag in FLAGS}
