"""USD-only pricing consistency (regression for the "KES 1,500" shown in
the initial HTML of /resources and premium Resource pages).

Fixture mirrors the production configuration with FICTIONAL data:
USD-only enabled currencies (default USD), Paystack card only, premium
Resources carrying a disabled KES row, an enabled USD row and stale legacy
`price`/`currency` (1500 / KES), and Circle Monthly/Yearly priced in USD.
Paystack is always mocked: these tests prove amount/currency/reference
handling inside WSF only, never real USD processing or settlement.
"""
import json
import re
import uuid
from datetime import date
from unittest.mock import patch

import pytest

from app.extensions import db
from tests.conftest import auth_headers
from tests.test_spa_shell_structured_data_phase2a import FIXTURE_INDEX_PATH, _structured_data_json_by_attr

ADMIN = {"email": "usd-admin@example.invalid", "password": "supersecret1", "first_name": "Fictional",
         "last_name": "Admin", "country_code": "US"}
BUYER = {"email": "usd-buyer@example.invalid", "password": "supersecret1", "first_name": "Fictional",
         "last_name": "Buyer", "country_code": "US"}
GUEST_EMAIL = "usd-guest@example.invalid"


def _init(**kwargs):
    return {"authorization_url": "https://checkout.paystack.com/fictional", "access_code": "x",
            "reference": kwargs["reference"]}


def _register(client, app, payload, role=None):
    client.post("/api/v1/auth/register", json=payload)
    if role:
        from app.models.user import Role, User

        with app.app_context():
            user = User.query.filter_by(email=payload["email"]).first()
            user.roles.append(Role.query.filter_by(name=role).first())
            db.session.commit()
    login = client.post("/api/v1/auth/login", json={"email": payload["email"], "password": payload["password"]})
    return login.get_json()["data"]["access_token"]


def _settings(enabled=("USD",), default="USD", paystack=True):
    return {"defaultCurrency": default, "enabledCurrencies": list(enabled), "providers": {
        "paystack": {"enabled": paystack, "methods": {"card": True, "google_pay": False, "apple_pay": False,
                                                      "mobile_money": False}}}}


def _save_settings(app, settings):
    from app.services.payment_settings import save_payment_settings

    with app.app_context():
        save_payment_settings(settings)
        db.session.commit()


@pytest.fixture()
def protected_root(app, tmp_path):
    app.config["PROTECTED_MEDIA_ROOT"] = str(tmp_path)
    return tmp_path


@pytest.fixture()
def usd_only(app, protected_root):
    """Production-like USD-only configuration (server capability KES+USD)."""
    app.config.update(PAYSTACK_ENABLED=True, PAYSTACK_SECRET_KEY="sk_test_fictional",
                      PAYSTACK_ALLOWED_CURRENCIES=["KES", "USD"], SPA_INDEX_PATH=FIXTURE_INDEX_PATH)
    _save_settings(app, _settings())
    return protected_root


@pytest.fixture()
def admin(client, app):
    return _register(client, app, ADMIN, "super_admin")


@pytest.fixture()
def buyer(client, app):
    return _register(client, app, BUYER)


def _resource(app, root, *, usd=1500, usd_enabled=True, kes_enabled=False, access_type="premium", name=None):
    from app.models.resource import Resource, ResourcePrice

    filename = f"{uuid.uuid4().hex}.pdf"
    (root / filename).write_bytes(b"%PDF-1.4 fictional workbook")
    slug = f"fictional-toolkit-{uuid.uuid4().hex[:6]}"
    with app.app_context():
        r = Resource(slug=slug, name=name or "Fictional Career Toolkit", access_type=access_type,
                     checkout_mode="guest", protected_file_path=filename,
                     protected_original_filename="toolkit.pdf", status="published", published_date=date.today(),
                     description=[], short_description="A fictional toolkit.", price=1500, currency="KES")
        r.prices.append(ResourcePrice(currency="KES", amount_minor=150000, enabled=kes_enabled))
        r.prices.append(ResourcePrice(currency="USD", amount_minor=usd, enabled=usd_enabled))
        db.session.add(r)
        db.session.commit()
    return slug


def _plans(app):
    from app.models.circle import CirclePlan, CirclePlanPrice

    with app.app_context():
        slugs = []
        for interval, usd in (("monthly", 1900), ("yearly", 19000)):
            plan = CirclePlan(slug=f"fictional-circle-{interval}", name=f"Fictional Circle {interval}",
                              billing_interval=interval, price=1500, currency="KES", status="active")
            plan.prices.append(CirclePlanPrice(currency="KES", amount_minor=150000, enabled=False))
            plan.prices.append(CirclePlanPrice(currency="USD", amount_minor=usd, enabled=True))
            db.session.add(plan)
            slugs.append(plan.slug)
        db.session.commit()
        return slugs


def _root(html):
    match = re.search(r'<div id="root"[^>]*>(.*?)</div>\s*(?:<script|</body>)', html, re.DOTALL)
    return match.group(1) if match else html


def _visible(html):
    """Initial HTML minus script/JSON blocks: what a visitor sees first."""
    return re.sub(r"<script\b.*?</script>", "", html, flags=re.DOTALL)


def _guest_start(client, slug, **body):
    payload = {"email": GUEST_EMAIL, "name": "Fictional Guest", "termsAccepted": True, "ageConfirmed": True, **body}
    with patch("app.services.resource_payments.initialize_transaction", side_effect=_init) as init:
        return client.post(f"/api/v1/checkout/resources/{slug}", json=payload), init


def _auth_start(client, token, slug, body=None):
    with patch("app.services.resource_payments.initialize_transaction", side_effect=_init) as init:
        return client.post(f"/api/v1/resources/{slug}/checkout", json=body or {}, headers=auth_headers(token)), init


def _payment(app, reference):
    from app.models.resource import ResourcePayment

    with app.app_context():
        p = ResourcePayment.query.filter_by(reference=reference).one()
        return {"amount": p.amount_subunits, "currency": p.currency, "status": p.status, "email": p.customer_email}


def _provider_success(app, reference, **overrides):
    p = _payment(app, reference)
    result = {"status": "success", "amount": p["amount"], "currency": p["currency"], "customer_email": p["email"],
              "provider_transaction_id": uuid.uuid4().hex[:12], "channel": "card",
              "paid_at": "2026-12-01T10:00:00.000Z", "gateway_response": "Successful", "reference": reference}
    result.update(overrides)
    return result


# --- 1-4: public API, initial HTML and JSON-LD --------------------------------------------------

def test_public_api_offers_only_usd_and_legacy_keys_follow_it(client, app, usd_only):
    slug = _resource(app, usd_only)
    data = client.get(f"/api/v1/resources/{slug}").get_json()["data"]
    assert [(p["currency"], p["amountMinor"], p["formatted"]) for p in data["prices"]] == [("USD", 1500, "$15.00")]
    assert data["defaultCurrency"] == "USD"
    assert (data["price"], data["currency"]) == (15, "USD")  # never the stale 1500 / KES
    assert "KES" not in json.dumps(data)


def test_listing_initial_html_shows_usd_price(client, app, usd_only):
    _resource(app, usd_only)
    html = client.get("/resources").get_data(as_text=True)
    assert "$15.00" in _root(html)
    assert "KES" not in _visible(html)


def test_detail_initial_html_shows_usd_price(client, app, usd_only):
    slug = _resource(app, usd_only)
    html = client.get(f"/resources/{slug}").get_data(as_text=True)
    assert "$15.00" in _root(html)
    assert "KES" not in _visible(html)


def test_resource_json_ld_offer_is_usd_15(client, app, usd_only):
    slug = _resource(app, usd_only)
    html = client.get(f"/resources/{slug}").get_data(as_text=True)
    offer = _structured_data_json_by_attr(html, "data-resource-structured-data")["offers"]
    assert (offer["price"], offer["priceCurrency"]) == ("15.00", "USD")


# --- 5-7: the other surfaces agree ----------------------------------------------------------------

def test_server_card_text_equals_the_option_react_preselects(client, app, usd_only):
    """React (ResourceCard/ResourceDetailPage) shows pickDefaultPrice(prices,
    defaultCurrency).formatted — the server's defaultCurrency is computed by
    the same rule, so the prerender and first-paint cards must show exactly
    that option's text."""
    from app.services.first_paint import resource_card

    slug = _resource(app, usd_only)
    data = client.get(f"/api/v1/resources/{slug}").get_json()["data"]
    chosen = next(p for p in data["prices"] if p["currency"] == data["defaultCurrency"])
    with app.app_context():
        assert chosen["formatted"] in resource_card(data)
    assert chosen["formatted"] in _root(client.get("/resources").get_data(as_text=True))


def test_homepage_and_career_hub_cards_keep_usd(client, app, usd_only):
    from app.models.resource import Resource
    from app.services.career_hub import build_resource_card
    from app.services.first_paint import resource_card
    from app.services.payment_settings import get_payment_settings

    slug = _resource(app, usd_only)
    data = client.get(f"/api/v1/resources/{slug}").get_json()["data"]
    with app.app_context():
        assert "$15.00" in resource_card(data) and "KES" not in resource_card(data)
        card = build_resource_card(Resource.query.filter_by(slug=slug).one(), get_payment_settings())
        assert [(p["currency"], p["formatted"]) for p in card["pricing"]["prices"]] == [("USD", "$15.00")]


def test_circle_shows_19_and_190_usd(client, app, usd_only):
    monthly, yearly = _plans(app)
    plans = {p["slug"]: p for p in client.get("/api/v1/circle/plans").get_json()["data"]}
    assert [p["formatted"] for p in plans[monthly]["prices"]] == ["$19.00"]
    assert [p["formatted"] for p in plans[yearly]["prices"]] == ["$190.00"]
    assert "KES" not in json.dumps(plans)
    root = _root(client.get("/circle").get_data(as_text=True))
    suffix = '<span class="ml-1 text-sm font-normal text-charcoal-600/70">'
    assert f"$19.00{suffix}/ month</span>" in root and f"$190.00{suffix}/ year</span>" in root and "KES" not in root


# --- 8-11: eligibility, unavailability, CMS saves -------------------------------------------------

def test_globally_disabled_kes_is_never_offered_even_with_an_enabled_row(client, app, usd_only, admin, buyer):
    slug = _resource(app, usd_only, kes_enabled=True)
    data = client.get(f"/api/v1/resources/{slug}").get_json()["data"]
    assert [p["currency"] for p in data["prices"]] == ["USD"]
    assert "KES" not in _visible(client.get(f"/resources/{slug}").get_data(as_text=True))
    # Admins still see (and can edit) every row.
    admin_rows = client.get(f"/api/v1/resources/{slug}", headers=auth_headers(admin)).get_json()["data"]["prices"]
    assert sorted(p["currency"] for p in admin_rows) == ["KES", "USD"]
    # 14: a new KES checkout is refused server-side (guest and signed in).
    res, init = _guest_start(client, slug, currency="KES")
    assert res.status_code == 422 and not init.called
    res, init = _auth_start(client, buyer, slug, {"currency": "KES"})
    assert res.status_code == 422 and not init.called


def test_no_eligible_price_never_falls_back_to_legacy_kes(client, app, usd_only):
    slug = _resource(app, usd_only, usd_enabled=False)
    data = client.get(f"/api/v1/resources/{slug}").get_json()["data"]
    assert data["prices"] == [] and (data["price"], data["currency"]) == (None, None)
    for path in ("/resources", f"/resources/{slug}"):
        html = client.get(path).get_data(as_text=True)
        assert "Price unavailable" in _root(html)
        assert "KES" not in _visible(html) and "1,500" not in _visible(html)
    ld = _structured_data_json_by_attr(client.get(f"/resources/{slug}").get_data(as_text=True),
                                       "data-resource-structured-data")
    assert "offers" not in ld
    res, init = _guest_start(client, slug)
    assert res.status_code == 422 and not init.called


def test_provider_outage_keeps_usd_visible_but_not_payable(client, app, usd_only, buyer):
    slug = _resource(app, usd_only)
    _save_settings(app, _settings(paystack=False))  # USD still enabled; provider off
    data = client.get(f"/api/v1/resources/{slug}").get_json()["data"]
    assert [(p["formatted"], p["checkoutAvailable"]) for p in data["prices"]] == [("$15.00", False)]
    assert "$15.00" in _root(client.get(f"/resources/{slug}").get_data(as_text=True))
    res, init = _auth_start(client, buyer, slug)
    assert res.status_code == 503 and res.get_json()["error"]["code"] == "payment_unavailable" and not init.called


def test_saving_unrelated_fields_never_reactivates_disabled_kes(client, app, usd_only, admin):
    from app.models.circle import CirclePlan
    from app.models.resource import Resource

    slug = _resource(app, usd_only)
    with app.app_context():
        r = Resource.query.filter_by(slug=slug).one()
        body = {"name": "Fictional Career Toolkit (edited)", "accessType": "premium", "status": "published",
                "protectedFilePath": r.protected_file_path,
                "description": [{"type": "paragraph", "text": "A fictional toolkit."}],
                "price": 1500, "currency": "KES"}  # an older client re-sending the legacy fields, no `prices`
    resp = client.put(f"/api/v1/resources/{slug}", json=body, headers=auth_headers(admin))
    assert resp.status_code == 200, resp.get_json()
    rows = {p["currency"]: (p["amountMinor"], p["enabled"]) for p in resp.get_json()["data"]["prices"]}
    assert rows == {"KES": (150000, False), "USD": (1500, True)}

    monthly, _ = _plans(app)
    for patch_body in ({"name": "Fictional Circle (renamed)"}, {"price": 1500, "currency": "KES"}):
        resp = client.patch(f"/api/v1/circle/plans/{monthly}", json=patch_body, headers=auth_headers(admin))
        assert resp.status_code == 200, resp.get_json()
    with app.app_context():
        plan = CirclePlan.query.filter_by(slug=monthly).one()
        assert {p.currency: (p.amount_minor, p.enabled) for p in plan.prices} == {
            "KES": (150000, False), "USD": (1900, True)}


# --- 12-13: checkout uses the USD amount; mocked Paystack round trip --------------------------------

def test_guest_checkout_charges_usd_and_delivers_once(client, app, usd_only):
    from app.models.resource import ResourcePurchase
    from app.services.resource_payments import consume_verified_resource_payment

    slug = _resource(app, usd_only)
    res, init = _guest_start(client, slug)
    assert res.status_code == 201, res.get_json()
    reference = res.get_json()["data"]["reference"]
    assert init.call_args.kwargs["amount_subunits"] == 1500 and init.call_args.kwargs["currency"] == "USD"
    assert _payment(app, reference)["amount"] == 1500 and _payment(app, reference)["currency"] == "USD"
    with patch("app.services.purchase_delivery.send_email", return_value=True), \
            patch("app.services.resource_payments.verify_transaction", return_value=_provider_success(app, reference)):
        for _ in range(2):  # repeated confirmation is idempotent
            assert client.get(f"/api/v1/checkout/payments/{reference}").get_json()["data"]["state"] == "paid"
    with app.app_context():
        assert consume_verified_resource_payment(reference)["outcome"] == "already_consumed"
        assert ResourcePurchase.query.filter_by(payment_reference=reference).count() == 1


def test_authenticated_checkout_charges_usd_and_rejects_a_mismatched_currency(client, app, usd_only, buyer):
    from app.models.resource import ResourcePurchase

    slug = _resource(app, usd_only)
    res, init = _auth_start(client, buyer, slug)
    assert res.status_code in (200, 201), res.get_json()
    reference = res.get_json()["data"]["reference"]
    assert init.call_args.kwargs["amount_subunits"] == 1500 and init.call_args.kwargs["currency"] == "USD"
    # A provider result in another currency (or another reference's amount) never grants access.
    wrong = _provider_success(app, reference, currency="KES", amount=150000)
    with patch("app.services.resource_payments.verify_transaction", return_value=wrong):
        body = client.get(f"/api/v1/resources/payments/{reference}", headers=auth_headers(buyer)).get_json()["data"]
    assert body["purchaseActivated"] is not True
    with app.app_context():
        assert ResourcePurchase.query.filter_by(payment_reference=reference).count() == 0


def test_authenticated_usd_purchase_is_granted_once(client, app, usd_only, buyer):
    from app.models.resource import ResourcePurchase

    slug = _resource(app, usd_only)
    reference = _auth_start(client, buyer, slug)[0].get_json()["data"]["reference"]
    with patch("app.services.resource_payments.verify_transaction", return_value=_provider_success(app, reference)):
        for _ in range(2):
            body = client.get(f"/api/v1/resources/payments/{reference}", headers=auth_headers(buyer)).get_json()["data"]
            assert body["status"] == "consumed"
    with app.app_context():
        assert ResourcePurchase.query.filter_by(payment_reference=reference).count() == 1
    assert client.post(f"/api/v1/resources/{slug}/access", headers=auth_headers(buyer)).status_code == 200


# --- 15-18: multi-currency, history, free content, switches -----------------------------------------

def test_multi_currency_still_works_when_explicitly_enabled(client, app, usd_only, buyer):
    _save_settings(app, {**_settings(enabled=("USD", "KES")),
                         "providers": {"paystack": {"enabled": True, "methods": {
                             "card": True, "google_pay": False, "apple_pay": False, "mobile_money": True}}}})
    slug = _resource(app, usd_only, kes_enabled=True)
    data = client.get(f"/api/v1/resources/{slug}").get_json()["data"]
    assert sorted(p["currency"] for p in data["prices"]) == ["KES", "USD"] and data["defaultCurrency"] == "USD"
    methods = {p["currency"]: [m["key"] for m in p["paymentMethods"]] for p in data["prices"]}
    assert "mobile_money" not in methods["USD"] and "mobile_money" in methods["KES"]  # M-PESA is KES-only
    res, init = _auth_start(client, buyer, slug, {"currency": "KES"})
    assert res.status_code in (200, 201) and init.call_args.kwargs["amount_subunits"] == 150000


def test_historical_kes_purchase_and_receipt_are_untouched(client, app, usd_only, buyer):
    """A KES purchase made while KES was enabled keeps its record and access
    after the site moves to USD-only."""
    from app.models.resource import ResourcePayment, ResourcePurchase

    _save_settings(app, _settings(enabled=("USD", "KES")))
    slug = _resource(app, usd_only, kes_enabled=True)
    reference = _auth_start(client, buyer, slug, {"currency": "KES"})[0].get_json()["data"]["reference"]
    with patch("app.services.resource_payments.verify_transaction", return_value=_provider_success(app, reference)):
        client.get(f"/api/v1/resources/payments/{reference}", headers=auth_headers(buyer))
    with app.app_context():
        before = ResourcePayment.query.filter_by(reference=reference).one()
        snapshot = (before.amount_subunits, before.currency, before.status)
    _save_settings(app, _settings())  # USD only from now on
    with app.app_context():
        after = ResourcePayment.query.filter_by(reference=reference).one()
        assert (after.amount_subunits, after.currency, after.status) == snapshot == (150000, "KES", snapshot[2])
        assert ResourcePurchase.query.filter_by(payment_reference=reference, status="active").count() == 1
    assert client.post(f"/api/v1/resources/{slug}/access", headers=auth_headers(buyer)).status_code == 200


def test_free_resources_are_unaffected(client, app, usd_only):
    slug = _resource(app, usd_only, access_type="direct_download", name="Fictional Free Guide")
    data = client.get(f"/api/v1/resources/{slug}").get_json()["data"]
    assert data["isFree"] is True and data["prices"] == []
    html = client.get(f"/resources/{slug}").get_data(as_text=True)
    offer = _structured_data_json_by_attr(html, "data-resource-structured-data")["offers"]
    assert offer["price"] == 0 and "priceCurrency" not in offer  # never the legacy KES
    assert client.post(f"/api/v1/resources/{slug}/access").status_code == 200


def test_advanced_commerce_switches_stay_off(client, app, usd_only):
    from app.services.commerce_activation import FLAGS, get_activation

    _resource(app, usd_only)
    client.get("/resources")
    with app.app_context():
        assert len(FLAGS) == 10 and get_activation() == {flag: False for flag in FLAGS}
