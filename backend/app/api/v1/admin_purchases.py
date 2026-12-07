"""Studio: digital purchase orders (premium Resources, guest and account).

Each row is one checkout attempt (ResourcePayment) with its resulting
purchase, if any. Staff can review, re-check a payment WITH PAYSTACK,
resend the customer's access email, and record a refund or revocation.
There is deliberately no "mark as paid": a payment only ever becomes paid
through Paystack verification (status poll, webhook or the re-check here).
"""
from datetime import datetime, timezone

from flask import Blueprint, request
from flask_jwt_extended import current_user
from flask_restful import Api, Resource
from sqlalchemy import func, or_

from app.auth.decorators import permission_required
from app.extensions import db
from app.models.audit import AuditLog
from app.models.learning import LearningProgram
from app.models.resource import Resource as ResourceModel
from app.models.resource import ResourceDownloadToken, ResourcePayment, ResourcePurchase
from app.services import purchase_delivery as delivery
from app.services.guest_checkout import (
    CheckoutSettingsError,
    checkout_settings_payload,
    save_checkout_settings,
)
from app.services.audit import log_action
from app.utils.responses import ApiError, success_response

admin_purchases_bp = Blueprint("admin_purchases", __name__)
api = Api(admin_purchases_bp)

PERMISSION = "orders.manage"


def _parse_date(value, end=False):
    if not value:
        return None
    try:
        day = datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        raise ApiError("Dates must be YYYY-MM-DD.", 422, code="validation_error")
    if end:
        day = day.replace(hour=23, minute=59, second=59)
    return day.replace(tzinfo=timezone.utc)


def _row(payment):
    purchase = db.session.get(ResourcePurchase, payment.purchase_id) if payment.purchase_id else None
    item = payment.item
    kind = payment.kind
    is_course = kind in ("course", "bundle")
    snapshot = payment.provider_snapshot or {}
    bundle = payment.bundle_snapshot or {}
    return {
        "reference": payment.reference,
        "createdAt": payment.created_at.isoformat() if payment.created_at else None,
        "checkoutMode": payment.checkout_mode,
        "customerEmail": payment.customer_email,
        "customerName": payment.customer_name,
        "accountUserId": payment.user_id,
        "kind": kind,
        "productName": bundle.get("name") or ((item.title if is_course else item.name) if item else None),
        "productSlug": item.slug if item else None,
        "productType": "Course" if kind == "course" else "Course bundle" if kind == "bundle"
        else (item.type if item else None),
        "bundlePrograms": [p.get("title") for p in bundle.get("programs", [])] if kind == "bundle" else None,
        "amount": payment.amount_subunits,
        "currency": payment.currency,
        "amountLabel": delivery.format_money(payment.amount_subunits, payment.currency),
        "discount": _discount(payment),
        "paymentStatus": payment.status,
        "verifiedAt": payment.verified_at.isoformat() if payment.verified_at else None,
        "paidAt": payment.paid_at.isoformat() if payment.paid_at else None,
        "reconciliationRequired": bool(snapshot.get("reconciliation_required")),
        "mismatches": snapshot.get("mismatches") or [],
        "channel": payment.provider_channel,
        "termsVersion": payment.terms_version,
        "purchase": None if purchase is None else {
            "orderNumber": purchase.order_number,
            "status": purchase.status,
            "claimed": purchase.checkout_mode == "guest" and purchase.claimed_at is not None,
            "activationPending": is_course and purchase.user_id is None and purchase.status == "active",
            "partialRefunds": _partial_refunds(purchase),
            "claimedAt": purchase.claimed_at.isoformat() if purchase.claimed_at else None,
            "ownerUserId": purchase.user_id,
            "emailStatus": purchase.confirmation_email_status,
            "emailSentAt": purchase.confirmation_email_sent_at.isoformat() if purchase.confirmation_email_sent_at else None,
            "revokedAt": purchase.revoked_at.isoformat() if purchase.revoked_at else None,
            "revocationReason": purchase.revocation_reason,
        },
    }


def _discount(payment):
    from app.services.discounts import snapshot_summary

    return snapshot_summary(payment)


def _partial_refunds(purchase):
    from app.models.bundles import PurchasePartialRefund

    rows = PurchasePartialRefund.query.filter_by(purchase_id=purchase.id).order_by(PurchasePartialRefund.id).all()
    return [{"amount": r.amount_minor, "currency": r.currency,
             "amountLabel": delivery.format_money(r.amount_minor, r.currency), "reason": r.reason,
             "providerReference": r.provider_reference,
             "createdAt": r.created_at.isoformat() if r.created_at else None} for r in rows]


def _payment_or_404(reference):
    payment = ResourcePayment.query.filter_by(reference=reference).first()
    if payment is None:
        raise ApiError("Order not found.", 404, code="not_found")
    return payment


class AdminPurchaseListResource(Resource):
    @permission_required(PERMISSION)
    def get(self):
        args = request.args
        query = ResourcePayment.query.outerjoin(ResourcePurchase, ResourcePurchase.id == ResourcePayment.purchase_id) \
            .outerjoin(ResourceModel, ResourceModel.id == ResourcePayment.resource_id) \
            .outerjoin(LearningProgram, LearningProgram.id == ResourcePayment.learning_program_id)
        if args.get("kind") == "course":
            query = query.filter(ResourcePayment.learning_program_id.isnot(None))
        elif args.get("kind") == "bundle":
            query = query.filter(ResourcePayment.course_bundle_id.isnot(None))
        elif args.get("kind") == "download":
            query = query.filter(ResourcePayment.resource_id.isnot(None))
        if args.get("activation") == "pending":
            query = query.filter(ResourcePurchase.learning_program_id.isnot(None), ResourcePurchase.user_id.is_(None),
                                 ResourcePurchase.status == "active")
        if args.get("mode") in ("guest", "account"):
            query = query.filter(ResourcePayment.checkout_mode == args["mode"])
        if args.get("paymentStatus"):
            query = query.filter(ResourcePayment.status == args["paymentStatus"])
        if args.get("purchaseStatus"):
            query = query.filter(ResourcePurchase.status == args["purchaseStatus"])
        if args.get("fulfilled") == "yes":
            query = query.filter(ResourcePayment.purchase_id.isnot(None))
        elif args.get("fulfilled") == "no":
            query = query.filter(ResourcePayment.purchase_id.is_(None))
        if args.get("claimed") == "yes":
            query = query.filter(ResourcePurchase.checkout_mode == "guest", ResourcePurchase.claimed_at.isnot(None))
        elif args.get("claimed") == "no":
            query = query.filter(ResourcePurchase.checkout_mode == "guest", ResourcePurchase.user_id.is_(None))
        if args.get("currency"):
            query = query.filter(ResourcePayment.currency == args["currency"].upper())
        if args.get("productType"):
            query = query.filter(ResourceModel.type == args["productType"])
        if args.get("emailStatus"):
            query = query.filter(ResourcePurchase.confirmation_email_status == args["emailStatus"])
        start, end = _parse_date(args.get("from")), _parse_date(args.get("to"), end=True)
        if start:
            query = query.filter(ResourcePayment.created_at >= start)
        if end:
            query = query.filter(ResourcePayment.created_at <= end)
        q = (args.get("q") or "").strip().lower()
        if q:
            like = f"%{q}%"
            query = query.filter(or_(func.lower(ResourcePayment.customer_email).like(like),
                                     func.lower(ResourcePayment.reference).like(like),
                                     func.lower(ResourcePurchase.order_number).like(like),
                                     func.lower(ResourceModel.name).like(like),
                                     func.lower(LearningProgram.title).like(like)))
        page = max(1, request.args.get("page", 1, type=int))
        per_page = max(1, min(100, request.args.get("per_page", 25, type=int)))
        result = query.order_by(ResourcePayment.created_at.desc()).paginate(page=page, per_page=per_page,
                                                                            error_out=False)
        return success_response([_row(p) for p in result.items],
                                meta={"page": result.page, "per_page": result.per_page, "total": result.total,
                                      "total_pages": result.pages})


class AdminPurchaseDetailResource(Resource):
    @permission_required(PERMISSION)
    def get(self, reference):
        payment = _payment_or_404(reference)
        row = _row(payment)
        ids = [str(payment.id)] + ([str(payment.purchase_id)] if payment.purchase_id else [])
        history = (AuditLog.query.filter(AuditLog.entity_type.in_(("ResourcePayment", "ResourcePurchase")),
                                         AuditLog.entity_id.in_(ids))
                   .order_by(AuditLog.created_at.asc()).all())
        row["history"] = [{"action": h.action, "at": h.created_at.isoformat(), "byUserId": h.user_id,
                           "changes": h.changes} for h in history
                          if (h.entity_type == "ResourcePayment" and h.entity_id == str(payment.id))
                          or (h.entity_type == "ResourcePurchase" and h.entity_id == str(payment.purchase_id))]
        if payment.purchase_id:
            row["downloadsIssued"] = ResourceDownloadToken.query.filter_by(purchase_id=payment.purchase_id).count()
        return success_response(row)


class AdminPurchaseReverifyResource(Resource):
    """Reconcile a pending payment by asking Paystack — the only way staff can
    move a payment forward. Never accepts a status from the request."""

    @permission_required(PERMISSION)
    def post(self, reference):
        from app.services.resource_payments import (
            _needs_reconciliation,
            _verify_with_provider_if_due,
            consume_verified_resource_payment,
        )

        payment = _payment_or_404(reference)
        reason = None
        if payment.status == "pending":
            payment, reason = _verify_with_provider_if_due(payment)
        if payment.status == "verified" and not _needs_reconciliation(payment):
            payment = consume_verified_resource_payment(payment.reference, actor_user=current_user)["payment"]
        log_action(current_user, "resource_payment.staff_reverified", "ResourcePayment", payment.id,
                   changes={"result": payment.status, "reason": reason})
        return success_response({**_row(payment), "reason": reason})


class AdminPurchaseResendResource(Resource):
    @permission_required(PERMISSION)
    def post(self, reference):
        payment = _payment_or_404(reference)
        purchase = db.session.get(ResourcePurchase, payment.purchase_id) if payment.purchase_id else None
        if purchase is None:
            raise ApiError("This order has no confirmed purchase yet.", 409, code="payment_not_confirmed")
        status = delivery.resend_purchase_access(purchase, current_user)
        return success_response({"emailStatus": status})


class AdminPurchaseRevokeResource(Resource):
    @permission_required(PERMISSION)
    def post(self, reference):
        body = request.get_json(silent=True) or {}
        status = body.get("status")
        reason = (body.get("reason") or "").strip()
        if not reason:
            raise ApiError("Please give a reason.", 422, code="validation_error", errors={"reason": ["Required."]})
        payment = _payment_or_404(reference)
        purchase = db.session.get(ResourcePurchase, payment.purchase_id) if payment.purchase_id else None
        if purchase is None:
            raise ApiError("This order has no purchase to revoke.", 409, code="payment_not_confirmed")
        if status == "refunded":
            from app.models.finance import PartnerSale

            if PartnerSale.query.filter_by(resource_payment_id=payment.id).first() is not None:
                # Batch D2: a partner sale's refund must also adjust the partner's
                # earnings, so it is recorded in Finance -> Sales, not here.
                raise ApiError("This is a partner course sale. Record the refund in Finance → Sales so the "
                               "partner's earnings are adjusted too.", 409, code="partner_refund_via_finance")
        purchase, changed = delivery.revoke_purchase(purchase, status=status, reason=reason, actor=current_user)
        return success_response({**_row(payment), "changed": changed})


class AdminPurchasePartialRefundResource(Resource):
    """Batch D4.6: record a partial refund. Access is never changed by it."""

    @permission_required(PERMISSION)
    def post(self, reference):
        from app.models.finance import PartnerSale
        from app.services.course_bundles import record_partial_refund

        body = request.get_json(silent=True) or {}
        payment = _payment_or_404(reference)
        purchase = db.session.get(ResourcePurchase, payment.purchase_id) if payment.purchase_id else None
        if purchase is None:
            raise ApiError("This order has no confirmed purchase yet.", 409, code="payment_not_confirmed")
        if PartnerSale.query.filter_by(resource_payment_id=payment.id).first() is not None:
            raise ApiError("This is a partner course sale. Record the refund in Finance → Sales so the "
                           "partner's earnings are adjusted too.", 409, code="partner_refund_via_finance")
        row, created = record_partial_refund(purchase, amount_minor=body.get("amountMinor"), reason=body.get("reason"),
                                             idempotency_key=body.get("idempotencyKey"),
                                             provider_reference=body.get("providerReference"), actor=current_user)
        return success_response({**_row(payment), "created": created}, status=201 if created else 200)


class AdminCheckoutSettingsResource(Resource):
    @permission_required(PERMISSION)
    def get(self):
        return success_response(checkout_settings_payload())

    @permission_required(PERMISSION)
    def put(self):
        try:
            saved = save_checkout_settings(request.get_json(silent=True) or {})
        except CheckoutSettingsError as exc:
            raise ApiError(str(exc), 422, code="validation_error")
        db.session.commit()
        log_action(current_user, "commerce_checkout.settings_update", "SiteSetting", None)
        return success_response({**checkout_settings_payload(), **saved})


api.add_resource(AdminPurchaseListResource, "/purchases")
api.add_resource(AdminPurchaseDetailResource, "/purchases/<string:reference>")
api.add_resource(AdminPurchaseReverifyResource, "/purchases/<string:reference>/reverify")
api.add_resource(AdminPurchaseResendResource, "/purchases/<string:reference>/resend-access")
api.add_resource(AdminPurchaseRevokeResource, "/purchases/<string:reference>/revoke")
api.add_resource(AdminPurchasePartialRefundResource, "/purchases/<string:reference>/partial-refund")
api.add_resource(AdminCheckoutSettingsResource, "/checkout-settings")
