"""Guest checkout and purchase access (no account needed).

/api/v1/checkout/...   starting a guest checkout and following it in the
                       same browser (HttpOnly checkout-session cookie).
/api/v1/purchases/...  emailed access links, purchase recovery, claiming a
                       guest purchase into a signed-in account, and the
                       signed-in "My purchases" list.

Nothing here creates a session, an account, or reveals whether an email
address has purchases or an account.
"""
from datetime import datetime, timezone

from flask import Blueprint, jsonify, make_response, request
from flask_jwt_extended import current_user, jwt_required
from flask_restful import Api, Resource
from marshmallow import Schema, ValidationError, fields, validate

from app.extensions import db, limiter
from app.models.resource import Resource as ResourceModel
from app.models.resource import ResourcePayment, ResourcePurchase
from app.services import purchase_delivery as delivery
from app.services.account_policy import get_account_policy, legal_document_version
from app.services.guest_checkout import (
    checkout_session_hash_from,
    get_checkout_settings,
    guest_checkout_available,
    new_checkout_session,
    set_checkout_cookie,
)
from app.services.rate_limits import limit
from app.services.resource_payments import get_guest_payment_or_404, get_guest_payment_status, start_guest_checkout
from app.utils.responses import ApiError, success_response

checkout_bp = Blueprint("checkout", __name__)
checkout_api = Api(checkout_bp)
purchases_bp = Blueprint("purchases", __name__)
purchases_api = Api(purchases_bp)

def _no_store(response):
    """Order state and access details are private: never cached anywhere."""
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


checkout_bp.after_request(_no_store)
purchases_bp.after_request(_no_store)

RECOVERY_MESSAGE = "If purchases are associated with this email address, we'll send you a secure link to access them."


class GuestCheckoutSchema(Schema):
    email = fields.Email(required=True, validate=validate.Length(max=255),
                         error_messages={"required": "Please enter your email address.",
                                         "invalid": "Please enter a valid email address."})
    name = fields.String(required=False, allow_none=True, validate=validate.Length(max=200))
    currency = fields.String(required=False, allow_none=True, validate=validate.Length(equal=3))
    terms_accepted = fields.Boolean(required=True, data_key="termsAccepted")
    age_confirmed = fields.Boolean(required=True, data_key="ageConfirmed")
    newsletter_opt_in = fields.Boolean(required=False, load_default=False, data_key="newsletterOptIn")
    # Batch D5: only the code text; the discount is computed server-side.
    discount_code = fields.String(required=False, allow_none=True, validate=validate.Length(max=60),
                                  data_key="discountCode")
    # Batch D6a: {code, source: "checkout_code" | "link", capturedAt}; read
    # by _referral(). Never affects the amount.
    referral = fields.Raw(required=False, allow_none=True)


def _referral(payload):
    """Batch D6a: the affiliate referral from a checkout body (or None)."""
    from app.services.affiliates import parse_referral

    raw = payload.get("referral") if isinstance(payload, dict) else None
    ref = parse_referral(raw)
    if ref and isinstance(ref.get("code"), str) and len(ref["code"]) <= 40:
        return ref
    return None


def _code(payload):
    """Batch D5: the code text from a signed-in checkout body (or None)."""
    value = payload.get("discountCode") if isinstance(payload, dict) else None
    return (value.strip()[:60] or None) if isinstance(value, str) else None


def _load(schema, payload):
    try:
        return schema.load(payload or {})
    except ValidationError as err:
        raise ApiError("Please check the highlighted fields.", 422, code="validation_error", errors=err.messages)


def _check_agreements(data):
    errors = {}
    if data["terms_accepted"] is not True:
        errors["termsAccepted"] = ["Please accept the Terms to continue."]
    minimum_age = get_account_policy()["minimumAge"]
    if data["age_confirmed"] is not True:
        errors["ageConfirmed"] = [f"Please confirm that you are at least {minimum_age} years old."]
    if errors:
        raise ApiError("Please check the highlighted fields.", 422, code="validation_error", errors=errors)


def _optional_newsletter(data, email):
    """The separate, unticked newsletter box: existing double opt-in only."""
    if not data.get("newsletter_opt_in"):
        return
    from app.services.engagement_settings import NEWSLETTER_CHECKBOX_CONSENT_VERSION
    from app.services.newsletter import request_subscription_safely

    request_subscription_safely(email=email, first_name=(data.get("name") or "").strip() or None,
                                placement="guest-checkout", consent_version=NEWSLETTER_CHECKBOX_CONSENT_VERSION)
    db.session.commit()


def _status_payload(payment, reason):
    purchase = db.session.get(ResourcePurchase, payment.purchase_id) if payment.purchase_id else None
    resource = payment.item
    state = {"consumed": "paid", "verified": "processing", "pending": "pending",
             "failed": "failed", "abandoned": "cancelled"}.get(payment.status, "pending")
    if payment.status == "verified" and payment.provider_snapshot \
            and payment.provider_snapshot.get("reconciliation_required"):
        state = "review"
    kind = payment.kind
    is_course = kind in ("course", "bundle")
    body = {"reference": payment.reference, "state": state, "reason": reason, "kind": kind,
            "productName": (resource.title if is_course else resource.name) if resource else None,
            "productSlug": resource.slug if resource else None}
    if kind == "bundle":
        body["programs"] = [{"title": p["title"], "slug": p["slug"]}
                            for p in (payment.bundle_snapshot or {}).get("programs", [])]
    if purchase is not None and state == "paid":
        body["order"] = {**delivery.purchase_summary(purchase),
                         "downloadAvailable": purchase.status == "active" and not is_course,
                         # Courses are activated from the emailed link (proof
                         # of the purchase inbox), then opened in the account.
                         "activationRequired": is_course and purchase.user_id is None,
                         "emailStatus": purchase.confirmation_email_status}
    return body


class GuestCheckoutResource(Resource):
    decorators = [limiter.limit(limit("guest_checkout"))]

    def post(self, slug):
        data = _load(GuestCheckoutSchema(), request.get_json(silent=True))
        resource = ResourceModel.query.filter_by(slug=slug).first()
        if resource is None or not resource.is_publicly_visible():
            raise ApiError("This item isn't available.", 404, code="not_found")
        if not guest_checkout_available(resource):
            raise ApiError("This item needs a WSF account to purchase. Please sign in.", 422,
                           code="account_required")
        _check_agreements(data)

        email = delivery.normalize_email(data["email"])
        raw_session, session_hash = new_checkout_session()
        result = start_guest_checkout(
            resource, email=email, name=(data.get("name") or "").strip() or None, currency=data.get("currency"),
            terms_version=legal_document_version("terms"), accepted_at=datetime.now(timezone.utc),
            session_hash=session_hash, discount_code=(data.get("discount_code") or "").strip() or None,
            referral=_referral(request.get_json(silent=True)))
        _optional_newsletter(data, email)
        response = make_response(jsonify({"success": True, "data": {
            "reference": result["reference"], "authorizationUrl": result["authorization_url"]}}), 201)
        return set_checkout_cookie(response, raw_session)


class GuestPaymentStatusResource(Resource):
    decorators = [limiter.limit("30 per minute")]

    def get(self, reference):
        payment, reason = get_guest_payment_status(reference, checkout_session_hash_from(request))
        return success_response(_status_payload(payment, reason))


class GuestPaymentDownloadResource(Resource):
    decorators = [limiter.limit(limit("purchase_download"))]

    def post(self, reference):
        payment = get_guest_payment_or_404(reference, checkout_session_hash_from(request))
        purchase = db.session.get(ResourcePurchase, payment.purchase_id) if payment.purchase_id else None
        if purchase is None:
            raise ApiError("This payment hasn't been confirmed yet.", 409, code="payment_not_confirmed")
        return success_response({"downloadUrl": delivery.issue_purchase_download(purchase)})


class CheckoutSettingsPublicResource(Resource):
    def get(self):
        settings = get_checkout_settings()
        public = {k: settings[k] for k in ("guestCheckoutEnabled", "checkoutHeading", "checkoutIntro", "supportEmail",
                                           "confirmationHeading", "confirmationMessage", "downloadInstructions",
                                           "recoveryIntro", "accountInvitation", "accessLinkDays")}
        public["minimumAge"] = get_account_policy()["minimumAge"]
        from app.services.commerce_activation import is_enabled

        # Batch D5: whether to offer a discount code field at all.
        public["discountCodesEnabled"] = is_enabled("discountCodes")
        public["affiliateProgramEnabled"] = is_enabled("affiliateProgram")
        return success_response(public)


class CourseCheckoutResource(Resource):
    """Standalone course. Signed in: the account checkout. Not signed in: the
    purchase-first checkout, only for courses set to it (activation after
    payment with the emailed link)."""
    decorators = [limiter.limit(limit("guest_checkout"))]

    def post(self, slug):
        from flask_jwt_extended import get_jwt_identity, verify_jwt_in_request

        from app.models.learning import LearningProgram
        from app.models.user import User
        from app.services.resource_payments import start_course_checkout, start_guest_course_checkout

        program = LearningProgram.query.filter_by(slug=slug).first()
        if program is None or program.status != "published":
            raise ApiError("This course isn't available.", 404, code="not_found")
        payload = request.get_json(silent=True) or {}
        verify_jwt_in_request(optional=True)
        identity = get_jwt_identity()
        if identity:
            user = db.session.get(User, int(identity))
            if user is None or not user.is_active or user.must_change_password:
                raise ApiError("Your account can't make purchases right now.", 403, code="account_inactive")
            result = start_course_checkout(user, program, payload.get("currency"), discount_code=_code(payload),
                                           referral=_referral(payload))
            return success_response({"reference": result["reference"],
                                     "authorizationUrl": result["authorization_url"]}, status=201)
        if program.checkout_mode != "purchase_first":
            raise ApiError("Please sign in to buy this course.", 401, code="account_required")
        data = _load(GuestCheckoutSchema(), payload)
        _check_agreements(data)
        email = delivery.normalize_email(data["email"])
        raw_session, session_hash = new_checkout_session()
        result = start_guest_course_checkout(
            program, email=email, name=(data.get("name") or "").strip() or None, currency=data.get("currency"),
            terms_version=legal_document_version("terms"), accepted_at=datetime.now(timezone.utc),
            session_hash=session_hash, discount_code=(data.get("discount_code") or "").strip() or None,
            referral=_referral(request.get_json(silent=True)))
        _optional_newsletter(data, email)
        response = make_response(jsonify({"success": True, "data": {
            "reference": result["reference"], "authorizationUrl": result["authorization_url"]}}), 201)
        return set_checkout_cookie(response, raw_session)


class BundleCheckoutResource(Resource):
    """Batch D4: a course bundle (a Shop product). Same pipeline as a single
    course: signed in = account checkout; otherwise purchase-first only for
    bundles set to it."""
    decorators = [limiter.limit(limit("guest_checkout"))]

    def post(self, slug):
        from flask_jwt_extended import get_jwt_identity, verify_jwt_in_request

        from app.models.commerce import Product
        from app.models.user import User
        from app.services.course_bundles import bundle_for_product
        from app.services.resource_payments import start_bundle_checkout, start_guest_bundle_checkout

        product = Product.query.filter_by(slug=slug).first()
        bundle = bundle_for_product(product) if product is not None else None
        if bundle is None or product.purchase_destination != "bundle":
            raise ApiError("This bundle isn't available.", 404, code="not_found")
        payload = request.get_json(silent=True) or {}
        verify_jwt_in_request(optional=True)
        identity = get_jwt_identity()
        if identity:
            user = db.session.get(User, int(identity))
            if user is None or not user.is_active or user.must_change_password:
                raise ApiError("Your account can't make purchases right now.", 403, code="account_inactive")
            result = start_bundle_checkout(user, bundle, payload.get("currency"),
                                           acknowledge_owned=payload.get("acknowledgeOwned") is True,
                                           discount_code=_code(payload), referral=_referral(payload))
            return success_response({"reference": result["reference"],
                                     "authorizationUrl": result["authorization_url"]}, status=201)
        if bundle.checkout_mode != "purchase_first":
            raise ApiError("Please sign in to buy this bundle.", 401, code="account_required")
        data = _load(GuestCheckoutSchema(), payload)
        _check_agreements(data)
        email = delivery.normalize_email(data["email"])
        raw_session, session_hash = new_checkout_session()
        result = start_guest_bundle_checkout(
            bundle, email=email, name=(data.get("name") or "").strip() or None, currency=data.get("currency"),
            terms_version=legal_document_version("terms"), accepted_at=datetime.now(timezone.utc),
            session_hash=session_hash, discount_code=(data.get("discount_code") or "").strip() or None,
            referral=_referral(request.get_json(silent=True)))
        _optional_newsletter(data, email)
        response = make_response(jsonify({"success": True, "data": {
            "reference": result["reference"], "authorizationUrl": result["authorization_url"]}}), 201)
        return set_checkout_cookie(response, raw_session)


class DiscountQuoteResource(Resource):
    """Batch D5: preview a discount code for one item. Advisory only (the
    checkout re-applies the code under lock and only that is charged).
    Body: {kind: resource|course|bundle, slug, currency?, code}."""
    decorators = [limiter.limit(limit("guest_checkout"))]

    def post(self):
        from flask_jwt_extended import get_jwt_identity, verify_jwt_in_request

        from app.models.user import User
        from app.services.discounts import quote

        payload = request.get_json(silent=True) or {}
        verify_jwt_in_request(optional=True)
        identity = get_jwt_identity()
        user = db.session.get(User, int(identity)) if identity else None
        item, currency, list_minor = _quote_item(payload.get("kind"), payload.get("slug"), payload.get("currency"))
        return success_response(quote(payload.get("code"), user=user, item=item, currency=currency,
                                      list_minor=list_minor))


def _quote_item(kind, slug, currency):
    """The same server price the checkout would charge."""
    if not isinstance(slug, str) or kind not in ("resource", "course", "bundle"):
        raise ApiError("Choose an item.", 422, code="validation_error")
    currency = currency if isinstance(currency, str) else None
    if kind == "resource":
        from app.services.resource_payments import ensure_resource_payable

        item = ResourceModel.query.filter_by(slug=slug).first()
        if item is None or not item.is_publicly_visible():
            raise ApiError("This item isn't available.", 404, code="not_found")
        price, _ = ensure_resource_payable(item, currency)
        return item, price.currency, price.amount_minor
    if kind == "course":
        from app.models.learning import LearningProgram
        from app.services.course_purchases import ensure_course_payable

        item = LearningProgram.query.filter_by(slug=slug).first()
        if item is None:
            raise ApiError("This course isn't available.", 404, code="not_found")
        price, _ = ensure_course_payable(item, currency)
        return item, price.currency, price.amount_minor
    from app.models.commerce import Product
    from app.services.course_bundles import bundle_for_product
    from app.services.resource_payments import _bundle_payable

    product = Product.query.filter_by(slug=slug).first()
    item = bundle_for_product(product) if product is not None else None
    if item is None:
        raise ApiError("This bundle isn't available.", 404, code="not_found")
    cur, amount, _ = _bundle_payable(item, currency)
    return item, cur, amount


checkout_api.add_resource(DiscountQuoteResource, "/discount-quote")
checkout_api.add_resource(CheckoutSettingsPublicResource, "/settings")
checkout_api.add_resource(BundleCheckoutResource, "/bundles/<string:slug>")
checkout_api.add_resource(CourseCheckoutResource, "/courses/<string:slug>")
checkout_api.add_resource(GuestCheckoutResource, "/resources/<string:slug>")
checkout_api.add_resource(GuestPaymentStatusResource, "/payments/<string:reference>")
checkout_api.add_resource(GuestPaymentDownloadResource, "/payments/<string:reference>/download")


# --- purchases ----------------------------------------------------------------------------------

class RecoverPurchasesResource(Resource):
    decorators = [limiter.limit(limit("purchase_recovery"))]

    def post(self):
        email = ((request.get_json(silent=True) or {}).get("email") or "").strip()
        if not email or "@" not in email or len(email) > 255:
            raise ApiError("Please enter a valid email address.", 422, code="validation_error",
                           errors={"email": ["Please enter a valid email address."]})
        delivery.request_recovery(email)
        return success_response(None, message=RECOVERY_MESSAGE)


def _body_token():
    return ((request.get_json(silent=True) or {}).get("token") or "").strip()


class PurchaseAccessResource(Resource):
    """POST, token in the body: an emailed secret never appears in a URL
    (so not in server logs, referrers or analytics)."""
    decorators = [limiter.limit("30 per minute")]

    def post(self):
        access, purchases = delivery.purchases_for_token(_body_token())
        return success_response({"purpose": access.purpose,
                                 "expiresAt": access.expires_at.isoformat(),
                                 "purchases": [delivery.purchase_summary(p) for p in purchases]})


class PurchaseAccessDownloadResource(Resource):
    decorators = [limiter.limit(limit("purchase_download"))]

    def post(self):
        order_number = ((request.get_json(silent=True) or {}).get("orderNumber") or "").strip()
        return success_response({"downloadUrl": delivery.download_via_token(_body_token(), order_number)})


class ClaimPurchasesResource(Resource):
    decorators = [jwt_required(), limiter.limit("10 per minute")]

    def post(self):
        token = ((request.get_json(silent=True) or {}).get("token") or "").strip()
        return success_response(delivery.claim_purchases(current_user, token))


class MyPurchasesResource(Resource):
    decorators = [jwt_required()]

    def get(self):
        purchases = (ResourcePurchase.query.filter_by(user_id=current_user.id)
                     .order_by(ResourcePurchase.purchased_at.desc()).all())
        return success_response([delivery.purchase_summary(p) for p in purchases])


class MyPurchaseDownloadResource(Resource):
    decorators = [jwt_required(), limiter.limit(limit("purchase_download"))]

    def post(self, order_number):
        purchase = ResourcePurchase.query.filter_by(user_id=current_user.id, order_number=order_number).first()
        if purchase is None:
            raise ApiError("Purchase not found.", 404, code="not_found")
        return success_response({"downloadUrl": delivery.issue_purchase_download(purchase)})


purchases_api.add_resource(RecoverPurchasesResource, "/recover")
purchases_api.add_resource(PurchaseAccessResource, "/access")
purchases_api.add_resource(PurchaseAccessDownloadResource, "/access/download")
purchases_api.add_resource(ClaimPurchasesResource, "/claim")
purchases_api.add_resource(MyPurchasesResource, "/mine")
purchases_api.add_resource(MyPurchaseDownloadResource, "/mine/<string:order_number>/download")

__all__ = ["checkout_bp", "purchases_bp", "ResourcePayment"]
