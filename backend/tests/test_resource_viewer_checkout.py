"""Signed-in checkout availability on the public Resource page (regression).

Root cause: GET /api/v1/resources/<slug> returned the CMS record
(_dump_admin_resource: every price row incl. the disabled KES one, no
checkoutAvailable, no guestCheckout, no viewer access) to any account with
resources.manage, and the public ResourceDetailPage used that same request.
The page then showed a currency dropdown, "unavailable online" and "contact
WSF" to signed-in staff. The public page now asks for ?view=public.

FICTIONAL data; Paystack is mocked (nothing proves real processing).
"""
import uuid
from unittest.mock import patch

import pytest

from app.extensions import db
from tests.conftest import auth_headers
from tests.test_usd_only_pricing import ADMIN, _register, _resource, protected_root, usd_only  # noqa: F401

PUBLIC = {"view": "public"}


def _user(client, app, tag, role=None, verified=True):
    from datetime import datetime, timezone

    from app.models.user import User

    payload = {"email": f"viewer-{tag}@example.invalid", "password": "supersecret1", "first_name": "Fictional",
               "last_name": tag.title(), "country_code": "US"}
    token = _register(client, app, payload, role)
    user = User.query.filter_by(email=payload["email"]).one()
    user.email_verified_at = datetime.now(timezone.utc) if verified else None
    db.session.commit()
    return auth_headers(token), user.id


def _guest_resource(app, root):
    from app.models.resource import Resource

    slug = _resource(app, root)
    Resource.query.filter_by(slug=slug).update({"checkout_mode": "guest"})
    db.session.commit()
    return slug, Resource.query.filter_by(slug=slug).one().id


def _circle(app, user_id, status):
    from app.models.circle import CirclePlan, CirclePlanPrice, CircleSubscription

    plan = CirclePlan(slug=f"fictional-circle-{uuid.uuid4().hex[:6]}", name="Fictional Circle",
                      billing_interval="monthly", price=0, currency="USD", status="active")
    plan.prices.append(CirclePlanPrice(currency="USD", amount_minor=1900, enabled=True))
    db.session.add(plan)
    db.session.flush()
    db.session.add(CircleSubscription(user_id=user_id, plan_id=plan.id, status=status, source="manual"))
    db.session.commit()


def _purchase(user_id, resource_id, currency, amount):
    from app.models.resource import ResourcePayment, ResourcePurchase

    reference = f"fictional-{currency.lower()}-{uuid.uuid4().hex[:8]}"
    db.session.add(ResourcePayment(reference=reference, user_id=user_id, resource_id=resource_id,
                                   amount_subunits=amount, currency=currency,
                                   customer_email="fictional@example.invalid", status="consumed"))
    db.session.add(ResourcePurchase(user_id=user_id, resource_id=resource_id, status="active",
                                    payment_reference=reference))
    db.session.commit()


def _view(client, slug, headers=None):
    return client.get(f"/api/v1/resources/{slug}", query_string=PUBLIC, headers=headers or {}).get_json()["data"]


def _checkout(client, slug, headers):
    def _init(**kw):
        return {"authorization_url": "https://checkout.paystack.com/fictional", "access_code": "x",
                "reference": kw["reference"]}

    with patch("app.services.resource_payments.initialize_transaction", side_effect=_init) as init:
        return client.post(f"/api/v1/resources/{slug}/checkout", json={}, headers=headers), init


def _offer(data):
    return [(p["currency"], p["amountMinor"], p["formatted"], p["checkoutAvailable"]) for p in data["prices"]]


USD_15 = [("USD", 1500, "$15.00", True)]


def test_root_cause_cms_record_vs_public_view_for_an_admin(client, app, usd_only):
    slug, _ = _guest_resource(app, usd_only)
    headers, _ = _user(client, app, "admin", "super_admin")
    cms = client.get(f"/api/v1/resources/{slug}", headers=headers).get_json()["data"]
    # The CMS editor still gets every row (incl. the disabled KES one) — unchanged.
    assert sorted((p["currency"], p["enabled"]) for p in cms["prices"]) == [("KES", False), ("USD", True)]
    assert "checkoutAvailable" not in cms["prices"][0] and "guestCheckout" not in cms
    # The public page's request gets exactly what an anonymous visitor gets.
    public = _view(client, slug, headers)
    anon = _view(client, slug)
    assert _offer(public) == _offer(anon) == USD_15
    assert public["defaultCurrency"] == "USD" and public["guestCheckout"] is True


@pytest.mark.parametrize("tag,role", [("verified", None), ("superadmin", "super_admin")])
def test_signed_in_visitors_without_entitlement_can_buy_usd_15(client, app, usd_only, tag, role):
    slug, _ = _guest_resource(app, usd_only)
    headers, _ = _user(client, app, tag, role)
    data = _view(client, slug, headers)
    assert _offer(data) == USD_15 and data["viewerCanAccess"] is False
    res, init = _checkout(client, slug, headers)
    assert res.status_code in (200, 201), res.get_json()
    assert (init.call_args.kwargs["amount_subunits"], init.call_args.kwargs["currency"]) == (1500, "USD")


def test_unverified_user_sees_the_usd_price_but_must_confirm_email_first(client, app, usd_only):
    """Existing security rule, preserved: signed-in checkout needs a confirmed
    email. The page still shows the real, payable USD price."""
    slug, _ = _guest_resource(app, usd_only)
    headers, _ = _user(client, app, "unverified", verified=False)
    assert _offer(_view(client, slug, headers)) == USD_15
    res, init = _checkout(client, slug, headers)
    assert res.status_code == 403 and res.get_json()["error"]["code"] == "email_verification_required"
    assert not init.called


def test_active_circle_member_gets_access_not_a_charge(client, app, usd_only):
    slug, _ = _guest_resource(app, usd_only)
    headers, uid = _user(client, app, "circle")
    _circle(app, uid, "active")
    data = _view(client, slug, headers)
    assert data["viewerCanAccess"] is True and data["viewerAccessSource"] == "circle"
    assert _offer(data) == USD_15  # price still shown truthfully
    res, init = _checkout(client, slug, headers)
    assert res.status_code == 409 and res.get_json()["error"]["code"] == "included_with_circle" and not init.called
    assert client.post(f"/api/v1/resources/{slug}/access", headers=headers).status_code == 200


def test_expired_circle_member_can_buy(client, app, usd_only):
    slug, _ = _guest_resource(app, usd_only)
    headers, uid = _user(client, app, "expired")
    _circle(app, uid, "expired")
    data = _view(client, slug, headers)
    assert data["viewerCanAccess"] is False and _offer(data) == USD_15
    res, init = _checkout(client, slug, headers)
    assert res.status_code in (200, 201) and init.call_args.kwargs["amount_subunits"] == 1500


@pytest.mark.parametrize("currency,amount", [("USD", 1500), ("KES", 150000)])
def test_previous_purchasers_keep_access_and_are_never_charged_again(client, app, usd_only, currency, amount):
    slug, resource_id = _guest_resource(app, usd_only)
    headers, uid = _user(client, app, f"buyer-{currency.lower()}")
    _purchase(uid, resource_id, currency, amount)
    data = _view(client, slug, headers)
    assert data["viewerCanAccess"] is True and data["viewerAccessSource"] == "purchase"
    res, init = _checkout(client, slug, headers)
    assert res.status_code == 409 and not init.called
    assert client.post(f"/api/v1/resources/{slug}/access", headers=headers).status_code == 200


def test_genuine_unavailability_is_still_enforced_for_signed_in_users(client, app, usd_only):
    from app.services.payment_settings import save_payment_settings
    from tests.test_usd_only_pricing import _settings

    slug, _ = _guest_resource(app, usd_only)
    headers, _ = _user(client, app, "outage")
    save_payment_settings(_settings(paystack=False))
    db.session.commit()
    assert _offer(_view(client, slug, headers)) == [("USD", 1500, "$15.00", False)]
    res, init = _checkout(client, slug, headers)
    assert res.status_code == 503 and not init.called


def test_sign_in_and_out_give_consistent_payloads(client, app, usd_only):
    """Same client, no restart: anonymous -> admin -> anonymous."""
    slug, _ = _guest_resource(app, usd_only)
    anon_before = _view(client, slug)
    headers, _ = _user(client, app, "switcher", "super_admin")
    signed_in = _view(client, slug, headers)
    anon_after = _view(client, slug)
    assert _offer(anon_before) == _offer(signed_in) == _offer(anon_after) == USD_15
    assert anon_after["viewerCanAccess"] is False and anon_after["guestCheckout"] is True


def test_resource_api_responses_are_not_cacheable_as_shared(client, app, usd_only):
    """Viewer-specific JSON must never be served from a shared cache."""
    slug, _ = _guest_resource(app, usd_only)
    res = client.get(f"/api/v1/resources/{slug}", query_string=PUBLIC)
    assert "public" not in (res.headers.get("Cache-Control") or "")


def test_advanced_commerce_switches_stay_off(client, app, usd_only):
    from app.services.commerce_activation import FLAGS, get_activation

    assert len(FLAGS) == 10 and get_activation() == {flag: False for flag in FLAGS}
