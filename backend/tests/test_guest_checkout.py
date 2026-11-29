"""Guest checkout: buy a premium Resource with an email address only.
Paystack and email are mocked; nothing calls a real service."""
import hashlib
import hmac
import json
import threading
import uuid
from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch

import pytest

from tests.conftest import auth_headers

SECRET = "sk_test_guest"
EMAIL = "Reader@Example.invalid"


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


def _enable(app):
    app.config.update(PAYSTACK_ENABLED=True, PAYSTACK_SECRET_KEY=SECRET, PAYSTACK_ALLOWED_CURRENCIES=["KES", "USD"])


def _resource(app, root, *, access_type="premium", checkout_mode="guest", price=1500, currency="KES"):
    from app.extensions import db
    from app.models.resource import Resource
    from tests.pricing_helpers import seed_legacy_price

    filename = f"{uuid.uuid4().hex}.pdf"
    (root / filename).write_bytes(b"%PDF-1.4 guest ebook")
    with app.app_context():
        r = Resource(slug=f"ebook-{uuid.uuid4().hex[:8]}", name="Career Workbook", access_type=access_type,
                     checkout_mode=checkout_mode, protected_file_path=filename, protected_original_filename="workbook.pdf",
                     status="published", published_date=date.today(), description=[], price=price, currency=currency)
        seed_legacy_price(r)
        db.session.add(r)
        db.session.commit()
        return r.slug


def _init(**kwargs):
    return {"authorization_url": "https://checkout.paystack.com/x", "access_code": "x", "reference": kwargs["reference"]}


def _start(client, slug, **body):
    payload = {"email": EMAIL, "name": "Ada Reader", "termsAccepted": True, "ageConfirmed": True, **body}
    with patch("app.services.resource_payments.initialize_transaction", side_effect=_init) as init:
        res = client.post(f"/api/v1/checkout/resources/{slug}", json=payload)
    return res, init


def _payment(app, reference):
    from app.models.resource import ResourcePayment

    with app.app_context():
        p = ResourcePayment.query.filter_by(reference=reference).one()
        return {"amount": p.amount_subunits, "currency": p.currency, "email": p.customer_email, "status": p.status,
                "mode": p.checkout_mode, "user_id": p.user_id, "purchase_id": p.purchase_id}


def _success(app, reference, overrides=None, **more):
    overrides = {**(overrides or {}), **more}
    p = _payment(app, reference)
    result = {"status": "success", "amount": p["amount"], "currency": p["currency"], "customer_email": p["email"],
              "provider_transaction_id": uuid.uuid4().hex[:12], "channel": "card",
              "paid_at": "2026-11-29T10:00:00.000Z", "reference": reference}
    result.update(overrides)
    return result


def _poll(client, app, reference, result=None):
    with patch("app.services.resource_payments.verify_transaction", return_value=result or _success(app, reference)):
        return client.get(f"/api/v1/checkout/payments/{reference}")


def _purchased(client, app, protected_root, sent):
    _enable(app)
    slug = _resource(app, protected_root)
    res, _ = _start(client, slug)
    reference = res.get_json()["data"]["reference"]
    body = _poll(client, app, reference).get_json()["data"]
    return slug, reference, body


def _access_token(sent):
    import re

    return re.search(r"/purchases/access/(\S+)", sent[-1][2]).group(1)


# --- starting a checkout ------------------------------------------------------------------------

def test_guest_starts_checkout_without_an_account_and_server_sets_the_price(client, app, protected_root):
    _enable(app)
    slug = _resource(app, protected_root, price=1500)
    tampered, init = _start(client, slug, amount=1, price=1, amountSubunits=1)
    assert tampered.status_code == 422 and not init.called  # price fields are refused, never used
    res, init = _start(client, slug)
    assert res.status_code == 201, res.get_json()
    data = res.get_json()["data"]
    assert data["authorizationUrl"].startswith("https://checkout.paystack.com/")
    assert "wsf_checkout" in res.headers.get("Set-Cookie", "") and "HttpOnly" in res.headers["Set-Cookie"]
    p = _payment(app, data["reference"])
    assert p["amount"] == 150000 and p["currency"] == "KES" and p["mode"] == "guest" and p["user_id"] is None
    assert p["email"] == "reader@example.invalid"
    assert init.call_args.kwargs["amount_subunits"] == 150000
    assert "user_id" not in init.call_args.kwargs["metadata"]
    assert "refresh" not in res.headers.get("Set-Cookie", "")  # no session is created


def test_validation_is_field_level_and_needs_terms_and_age(client, app, protected_root):
    _enable(app)
    slug = _resource(app, protected_root)
    res, init = _start(client, slug, email="not-an-email", termsAccepted=False, ageConfirmed=False)
    assert res.status_code == 422 and not init.called
    assert "email" in res.get_json()["error"]["details"]
    res, _ = _start(client, slug, termsAccepted=False, ageConfirmed=False)
    details = res.get_json()["error"]["details"]
    assert set(details) == {"termsAccepted", "ageConfirmed"}


@pytest.mark.parametrize("access_type,mode", [("premium", "account"), ("member_only", "account"),
                                              ("circle_only", "account")])
def test_account_only_and_member_content_is_never_guest_purchasable(client, app, protected_root, access_type, mode):
    _enable(app)
    slug = _resource(app, protected_root, access_type=access_type, checkout_mode=mode)
    res, init = _start(client, slug)
    assert res.status_code == 422 and res.get_json()["error"]["code"] == "account_required" and not init.called


def test_global_switch_turns_guest_checkout_off(client, app, protected_root):
    from app.extensions import db
    from app.services.guest_checkout import save_checkout_settings

    _enable(app)
    slug = _resource(app, protected_root)
    with app.app_context():
        save_checkout_settings({"guestCheckoutEnabled": False})
        db.session.commit()
    res, _ = _start(client, slug)
    assert res.status_code == 422


def test_unsupported_currency_is_refused(client, app, protected_root):
    _enable(app)
    slug = _resource(app, protected_root)
    res, init = _start(client, slug, currency="EUR")
    assert res.status_code == 422 and not init.called


def test_newsletter_is_optional_and_unchecked_by_default(client, app, protected_root):
    _enable(app)
    slug = _resource(app, protected_root)
    with patch("app.services.newsletter.request_subscription_safely") as sub:
        _start(client, slug)
        assert not sub.called
        _start(client, slug, newsletterOptIn=True)
        assert sub.call_count == 1


# --- verification and delivery ------------------------------------------------------------------

def test_only_the_purchasing_browser_can_follow_the_payment(client, app, protected_root):
    _enable(app)
    slug = _resource(app, protected_root)
    reference = _start(client, slug)[0].get_json()["data"]["reference"]
    stranger = app.test_client()
    assert stranger.get(f"/api/v1/checkout/payments/{reference}").status_code == 404
    stranger.set_cookie("wsf_checkout", "guessed", path="/api/v1/checkout")
    assert stranger.get(f"/api/v1/checkout/payments/{reference}").status_code == 404
    assert stranger.post(f"/api/v1/checkout/payments/{reference}/download").status_code == 404
    assert client.get("/api/v1/checkout/payments/wsfresource-made-up").status_code == 404


def test_successful_guest_purchase_is_delivered_once(client, app, protected_root, sent):
    slug, reference, body = _purchased(client, app, protected_root, sent)
    assert body["state"] == "paid" and body["order"]["orderNumber"].startswith("WSFP-")
    assert body["order"]["downloadAvailable"] is True and body["order"]["amountLabel"]
    # Repeated polls and a webhook replay create nothing more.
    for _ in range(3):
        assert _poll(client, app, reference).get_json()["data"]["state"] == "paid"
    from app.models.resource import ResourcePurchase
    from app.services.resource_payments import consume_verified_resource_payment

    with app.app_context():
        assert consume_verified_resource_payment(reference)["outcome"] == "already_consumed"
        purchases = ResourcePurchase.query.filter_by(payment_reference=reference).all()
        assert len(purchases) == 1 and purchases[0].user_id is None and purchases[0].checkout_mode == "guest"
        assert purchases[0].confirmation_email_status == "sent"
    assert len(sent) == 1 and sent[0][0] == "reader@example.invalid"
    assert body["order"]["orderNumber"] in sent[0][1] and "Career Workbook" in sent[0][2]


def test_immediate_download_in_the_purchasing_browser(client, app, protected_root, sent):
    _slug, reference, _body = _purchased(client, app, protected_root, sent)
    res = client.post(f"/api/v1/checkout/payments/{reference}/download")
    assert res.status_code == 200
    url = res.get_json()["data"]["downloadUrl"]
    file = client.get(url)
    assert file.status_code == 200 and file.data.startswith(b"%PDF")
    assert 'filename=workbook.pdf' in file.headers["Content-Disposition"]
    assert "attachment" in file.headers["Content-Disposition"]


def test_concurrent_confirmations_create_one_purchase_and_one_email(client, app, protected_root, sent):
    from app.models.resource import ResourcePurchase
    from app.services.resource_payments import _verify_with_provider_for_webhook, consume_verified_resource_payment
    from app.models.resource import ResourcePayment

    _enable(app)
    slug = _resource(app, protected_root)
    reference = _start(client, slug)[0].get_json()["data"]["reference"]
    result = _success(app, reference)
    with app.app_context(), patch("app.services.resource_payments.verify_transaction", return_value=result):
        _verify_with_provider_for_webhook(ResourcePayment.query.filter_by(reference=reference).one())
    barrier, outcomes = threading.Barrier(5), []

    def consume():
        with app.app_context():
            barrier.wait()
            outcomes.append(consume_verified_resource_payment(reference)["outcome"])
    threads = [threading.Thread(target=consume) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert sorted(outcomes) == ["already_consumed"] * 4 + ["consumed"]
    with app.app_context():
        assert ResourcePurchase.query.filter_by(payment_reference=reference).count() == 1
    assert len(sent) == 1


@pytest.mark.parametrize("provider_status,state", [("failed", "failed"), ("abandoned", "cancelled"),
                                                   ("ongoing", "pending")])
def test_failed_cancelled_and_delayed_payments_deliver_nothing(client, app, protected_root, sent, provider_status, state):
    _enable(app)
    slug = _resource(app, protected_root)
    reference = _start(client, slug)[0].get_json()["data"]["reference"]
    body = _poll(client, app, reference, {"status": provider_status, "reference": reference}).get_json()["data"]
    assert body["state"] == state and "order" not in body
    assert client.post(f"/api/v1/checkout/payments/{reference}/download").status_code == 409
    assert sent == []


@pytest.mark.parametrize("field,value", [("amount", 1), ("currency", "USD"), ("reference", "other")])
def test_tampered_payment_is_held_for_review_not_delivered(client, app, protected_root, sent, field, value):
    _enable(app)
    slug = _resource(app, protected_root)
    reference = _start(client, slug)[0].get_json()["data"]["reference"]
    body = _poll(client, app, reference, _success(app, reference, {field: value})).get_json()["data"]
    assert body["state"] == "review" and "order" not in body and sent == []


def test_email_failure_never_undoes_the_purchase(client, app, protected_root):
    with patch("app.services.purchase_delivery.send_email", return_value=False):
        _slug, reference, body = _purchased(client, app, protected_root, [])
    assert body["state"] == "paid" and body["order"]["emailStatus"] == "failed"
    assert client.post(f"/api/v1/checkout/payments/{reference}/download").status_code == 200


def test_signed_webhook_delivers_a_guest_purchase(client, app, protected_root, sent):
    from app.models.resource import ResourcePurchase

    _enable(app)
    slug = _resource(app, protected_root)
    reference = _start(client, slug)[0].get_json()["data"]["reference"]
    raw = json.dumps({"event": "charge.success", "data": {"reference": reference}}).encode()
    with patch("app.services.resource_payments.verify_transaction", return_value=_success(app, reference)):
        forged = client.post("/api/v1/webhooks/paystack", data=raw,
                             headers={"Content-Type": "application/json", "x-paystack-signature": "0" * 128})
        with app.app_context():
            assert ResourcePurchase.query.filter_by(payment_reference=reference).count() == 0
        for _ in range(2):  # a redelivered webhook is a no-op
            signed = client.post("/api/v1/webhooks/paystack", data=raw, headers={
                "Content-Type": "application/json",
                "x-paystack-signature": hmac.new(SECRET.encode(), raw, hashlib.sha512).hexdigest()})
            assert signed.status_code == 200
    assert forged.status_code in (400, 401)
    with app.app_context():
        assert ResourcePurchase.query.filter_by(payment_reference=reference).count() == 1
    assert len(sent) == 1


# --- emailed access, expiry, refunds ------------------------------------------------------------

def test_emailed_link_works_in_any_browser_and_expires(client, app, protected_root, sent):
    _purchased(client, app, protected_root, sent)
    token = _access_token(sent)
    other = app.test_client()
    listing = other.get(f"/api/v1/purchases/access/{token}").get_json()["data"]
    assert listing["purpose"] == "access" and len(listing["purchases"]) == 1
    order = listing["purchases"][0]["orderNumber"]
    url = other.post(f"/api/v1/purchases/access/{token}/download", json={"orderNumber": order}).get_json()["data"]
    assert other.get(url["downloadUrl"]).status_code == 200
    assert other.post(f"/api/v1/purchases/access/{token}/download", json={"orderNumber": "WSFP-999999"}).status_code == 404
    assert other.get("/api/v1/purchases/access/not-a-real-token").status_code == 404
    from app.extensions import db
    from app.models.resource import PurchaseAccessToken

    with app.app_context():
        PurchaseAccessToken.query.update({"expires_at": datetime.now(timezone.utc) - timedelta(seconds=1)})
        db.session.commit()
    assert other.get(f"/api/v1/purchases/access/{token}").status_code == 404


def test_expired_download_authorization_is_refused(client, app, protected_root, sent):
    from app.extensions import db
    from app.models.resource import ResourceDownloadToken

    _slug, reference, _ = _purchased(client, app, protected_root, sent)
    url = client.post(f"/api/v1/checkout/payments/{reference}/download").get_json()["data"]["downloadUrl"]
    with app.app_context():
        ResourceDownloadToken.query.update({"expires_at": datetime.now(timezone.utc) - timedelta(seconds=1)})
        db.session.commit()
    assert client.get(url).status_code == 404


def test_refund_stops_downloads_and_unused_links(client, app, protected_root, sent):
    from app.models.resource import ResourcePurchase
    from app.services.purchase_delivery import revoke_purchase

    _slug, reference, _ = _purchased(client, app, protected_root, sent)
    token = _access_token(sent)
    url = client.post(f"/api/v1/checkout/payments/{reference}/download").get_json()["data"]["downloadUrl"]
    with app.app_context():
        purchase = ResourcePurchase.query.filter_by(payment_reference=reference).one()
        _, changed = revoke_purchase(purchase, status="refunded", reason="Refunded in Paystack", actor=None)
        _, again = revoke_purchase(purchase, status="refunded", reason="dup", actor=None)
        assert changed is True and again is False
        assert purchase.status == "refunded"
    assert client.get(url).status_code == 404
    assert client.post(f"/api/v1/checkout/payments/{reference}/download").status_code == 409
    assert client.get(f"/api/v1/purchases/access/{token}").status_code == 404


# --- recovery -----------------------------------------------------------------------------------

def test_recovery_is_uniform_and_only_emails_real_customers(client, app, protected_root, sent):
    _purchased(client, app, protected_root, sent)
    before = len(sent)
    known = client.post("/api/v1/purchases/recover", json={"email": "READER@example.invalid"})
    unknown = client.post("/api/v1/purchases/recover", json={"email": "nobody@example.invalid"})
    assert known.status_code == unknown.status_code == 200
    assert known.get_json()["message"] == unknown.get_json()["message"]
    assert len(sent) == before + 1 and "/purchases/access/" in sent[-1][2]
    # Cooldown: a burst sends no more emails, and the answer stays the same.
    client.post("/api/v1/purchases/recover", json={"email": "reader@example.invalid"})
    assert len(sent) == before + 1
    listing = client.get(f"/api/v1/purchases/access/{_access_token(sent)}").get_json()["data"]
    assert listing["purpose"] == "recovery" and len(listing["purchases"]) == 1


def test_recovery_is_rate_limited(client, app):
    codes = [client.post("/api/v1/purchases/recover", json={"email": f"x{i}@example.invalid"}).status_code
             for i in range(6)]
    assert codes[:5] == [200] * 5 and codes[5] == 429


# --- claiming into an account -------------------------------------------------------------------

def _member(client, email):
    from app.models.user import User

    client.post("/api/v1/auth/register", json={"email": email, "password": "supersecret1", "first_name": "M",
                                                "last_name": "B"})
    token = client.post("/api/v1/auth/login", json={"email": email, "password": "supersecret1"}).get_json()["data"]
    return auth_headers(token["access_token"]), User.query.filter_by(email=email).one().id


def test_claim_needs_the_emailed_token_and_a_verified_account(client, app, protected_root, sent):
    from app.extensions import db
    from app.models.resource import ResourcePurchase
    from app.models.user import User

    _slug, reference, _ = _purchased(client, app, protected_root, sent)
    token = _access_token(sent)
    headers, uid = _member(client, "member@example.invalid")
    assert client.post("/api/v1/purchases/claim", json={"token": "guessed"}, headers=headers).status_code == 404
    assert client.post("/api/v1/purchases/claim", json={"token": token}).status_code == 401
    user = db.session.get(User, uid)
    user.email_verified_at = None
    db.session.commit()
    assert client.post("/api/v1/purchases/claim", json={"token": token}, headers=headers).status_code == 403
    user.email_verified_at = datetime.now(timezone.utc)
    db.session.commit()
    res = client.post("/api/v1/purchases/claim", json={"token": token}, headers=headers)
    assert res.status_code == 200 and len(res.get_json()["data"]["claimed"]) == 1
    mine = client.get("/api/v1/purchases/mine", headers=headers).get_json()["data"]
    assert [p["orderNumber"] for p in mine] == res.get_json()["data"]["claimed"]
    again = client.post("/api/v1/purchases/claim", json={"token": token}, headers=headers).get_json()["data"]
    assert again == {"claimed": [], "alreadyOwned": []}
    p = ResourcePurchase.query.filter_by(payment_reference=reference).one()
    assert p.user_id == uid and p.claimed_at is not None


def test_concurrent_claims_by_two_accounts_have_one_winner(client, app, protected_root, sent):
    from app.extensions import db
    from app.models.resource import ResourcePurchase
    from app.models.user import User
    from app.services.purchase_delivery import claim_purchases

    _slug, reference, _ = _purchased(client, app, protected_root, sent)
    token = _access_token(sent)
    ids = [_member(client, f"claimer{i}@example.invalid")[1] for i in range(2)]
    barrier, results = threading.Barrier(2), []

    def claim(uid):
        with app.app_context():
            barrier.wait()
            results.append(claim_purchases(db.session.get(User, uid), token)["claimed"])
    threads = [threading.Thread(target=claim, args=(i,)) for i in ids]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert sorted(len(r) for r in results) == [0, 1]
    with app.app_context():
        assert ResourcePurchase.query.filter_by(payment_reference=reference).one().user_id in ids


def test_account_that_already_owns_it_keeps_its_own_purchase(client, app, protected_root, sent):
    from app.extensions import db
    from app.models.resource import Resource, ResourcePurchase

    slug, reference, _ = _purchased(client, app, protected_root, sent)
    headers, uid = _member(client, "owner@example.invalid")
    resource = Resource.query.filter_by(slug=slug).one()
    db.session.add(ResourcePurchase(user_id=uid, resource_id=resource.id, status="active", order_number="WSFP-OWN001"))
    db.session.commit()
    res = client.post("/api/v1/purchases/claim", json={"token": _access_token(sent)}, headers=headers).get_json()["data"]
    assert res["claimed"] == [] and len(res["alreadyOwned"]) == 1
    assert ResourcePurchase.query.filter_by(payment_reference=reference).one().user_id is None


def test_registered_checkout_is_unchanged(client, app, protected_root):
    _enable(app)
    slug = _resource(app, protected_root, checkout_mode="account")
    headers, _ = _member(client, "buyer@example.invalid")
    with patch("app.services.resource_payments.initialize_transaction", side_effect=_init):
        res = client.post(f"/api/v1/resources/{slug}/checkout", headers=headers)
    assert res.status_code == 201
    detail = client.get(f"/api/v1/resources/{slug}").get_json()["data"]
    assert detail["guestCheckout"] is False and detail["requiresAccount"] is True


# --- Studio order management --------------------------------------------------------------------

def _staff(client, app, role="orders_manager"):
    from app.extensions import db
    from app.models.user import Role, User

    with app.app_context():
        u = User(email=f"{role}@example.invalid", first_name="S", last_name="T", is_active=True,
                 email_verified_at=datetime.now(timezone.utc))
        u.set_password("supersecret1")
        u.roles.append(Role.query.filter_by(name=role).first())
        db.session.add(u)
        db.session.commit()
    token = client.post("/api/v1/auth/login", json={"email": f"{role}@example.invalid",
                                                    "password": "supersecret1"}).get_json()["data"]["access_token"]
    return auth_headers(token)


def test_studio_orders_need_permission_and_filter_guest_purchases(client, app, protected_root, sent):
    _slug, reference, _ = _purchased(client, app, protected_root, sent)
    member, _ = _member(client, "plain@example.invalid")
    assert client.get("/api/v1/admin/commerce/purchases", headers=member).status_code == 403
    assert client.get("/api/v1/admin/commerce/purchases").status_code == 401
    staff = _staff(client, app)
    rows = client.get("/api/v1/admin/commerce/purchases?mode=guest&fulfilled=yes&claimed=no",
                      headers=staff).get_json()["data"]
    assert [r["reference"] for r in rows] == [reference]
    assert rows[0]["purchase"]["emailStatus"] == "sent" and rows[0]["customerEmail"] == "reader@example.invalid"
    assert client.get("/api/v1/admin/commerce/purchases?mode=account", headers=staff).get_json()["data"] == []
    detail = client.get(f"/api/v1/admin/commerce/purchases/{reference}", headers=staff).get_json()["data"]
    assert any(h["action"] == "resource_payment.consumed" for h in detail["history"])


def test_staff_can_reverify_resend_and_revoke_but_never_mark_paid(client, app, protected_root, sent):
    _enable(app)
    slug = _resource(app, protected_root)
    reference = _start(client, slug)[0].get_json()["data"]["reference"]
    staff = _staff(client, app)
    # No endpoint accepts a status from staff; re-verify asks Paystack.
    with patch("app.services.resource_payments.verify_transaction", return_value={"status": "ongoing",
                                                                                 "reference": reference}):
        pending = client.post(f"/api/v1/admin/commerce/purchases/{reference}/reverify", headers=staff,
                              json={"status": "consumed"}).get_json()["data"]
    assert pending["paymentStatus"] == "pending" and pending["purchase"] is None
    from app.extensions import db
    from app.models.resource import ResourcePayment

    with app.app_context():
        ResourcePayment.query.filter_by(reference=reference).update({"last_verification_attempt_at": None})
        db.session.commit()
    with patch("app.services.resource_payments.verify_transaction", return_value=_success(app, reference)):
        paid = client.post(f"/api/v1/admin/commerce/purchases/{reference}/reverify",
                           headers=staff).get_json()["data"]
    assert paid["paymentStatus"] == "consumed" and paid["purchase"]["status"] == "active"
    assert client.post(f"/api/v1/admin/commerce/purchases/{reference}/resend-access",
                       headers=staff).get_json()["data"]["emailStatus"] == "sent"
    assert len(sent) == 2
    assert client.post(f"/api/v1/admin/commerce/purchases/{reference}/revoke", headers=staff,
                       json={"status": "refunded"}).status_code == 422  # reason required
    revoked = client.post(f"/api/v1/admin/commerce/purchases/{reference}/revoke", headers=staff,
                          json={"status": "refunded", "reason": "Refunded in Paystack dashboard"}).get_json()["data"]
    assert revoked["purchase"]["status"] == "refunded" and revoked["changed"] is True
    assert client.post(f"/api/v1/admin/commerce/purchases/{reference}/resend-access",
                       headers=staff).status_code == 409


def test_checkout_settings_are_bounded(client, app):
    staff = _staff(client, app)
    assert client.put("/api/v1/admin/commerce/checkout-settings", headers=staff,
                      json={"downloadLinkMinutes": 100000}).status_code == 422
    assert client.put("/api/v1/admin/commerce/checkout-settings", headers=staff,
                      json={"secretKey": "x"}).status_code == 422
    ok = client.put("/api/v1/admin/commerce/checkout-settings", headers=staff,
                    json={"accessLinkDays": 7, "supportEmail": "help@example.invalid",
                          "checkoutHeading": "Secure checkout"}).get_json()["data"]
    assert ok["accessLinkDays"] == 7 and ok["bounds"]["accessLinkDays"]["max"] == 90
    public = client.get("/api/v1/checkout/settings").get_json()["data"]
    assert public["checkoutHeading"] == "Secure checkout" and "bounds" not in public
