"""Batch D7.2 / D7.3: platform commerce report and reconciliation.

Read-only. Nothing here writes, repairs or moves money: discrepancies are
listed for staff, who correct them through the existing explicit, audited
and idempotent workflows (re-verify a payment, record a refund, record a
settlement or a recovery).

Every figure is per currency (KES and USD are never added together), in
integer minor units. Definitions (also in COMMERCE_REPORTING.md):

* Gross transaction volume: amounts customers actually paid on payments the
  provider verified (status verified or consumed) in the period, by paid_at.
  Pending, failed and abandoned checkouts are never counted.
* Returned: per payment, the larger of the recorded full refund, the sum of
  partial refunds and the partner-sale refund adjustments (the same payment
  is never counted twice), plus chargebacks not won.
* Partner earnings and affiliate commissions: derived for sales in the
  period from each sale's terms snapshot, after refunds, chargebacks and
  reconciled deductions. They are obligations to third parties, not WSF
  revenue.
* WSF net retained before provider fees: gross - returned - partner earnings
  - affiliate commissions. Known provider fees are shown separately (only
  where reconciled); WSF's own fees are not known to the platform.
* Settlements: manual payments recorded in the period (by date paid) and,
  as of today, what is still owed and what must be recovered. Only a
  recorded settlement (with its external reference) counts as paid.
"""
import datetime as dt

from sqlalchemy import func

from app.extensions import db
from app.models.bundles import PurchasePartialRefund
from app.models.finance import PartnerSale, SaleAdjustment, Settlement
from app.models.learning import LearningProgram
from app.models.resource import ResourcePayment, ResourcePurchase
from app.services.finance_payloads import money

CURRENCIES = ("KES", "USD")
PAID_STATUSES = ("verified", "consumed")
KINDS = ("resource", "wsf_course", "partner_course", "bundle")
STALE_VERIFIED = dt.timedelta(minutes=15)


def _now():
    return dt.datetime.now(dt.timezone.utc)


def payment_kind(payment, program_provider=None):
    if payment.course_bundle_id:
        return "bundle"
    if payment.learning_program_id:
        return "partner_course" if (payment.commercial_snapshot or program_provider) else "wsf_course"
    return "resource"


def payment_returned(payment, purchase=None, sale=None):
    """(refunded, charged_back) for one payment, from the records that exist."""
    charged = int(payment.amount_subunits)
    full = charged if purchase is not None and purchase.status == "refunded" else 0
    partial = 0
    if purchase is not None:
        partial = int(db.session.query(func.coalesce(func.sum(PurchasePartialRefund.amount_minor), 0))
                      .filter(PurchasePartialRefund.purchase_id == purchase.id).scalar())
    sale_refund = chargeback = 0
    if sale is not None:
        for kind, total in db.session.query(SaleAdjustment.kind, func.sum(SaleAdjustment.amount_minor)) \
                .filter(SaleAdjustment.sale_id == sale.id).group_by(SaleAdjustment.kind):
            if kind == "refund":
                sale_refund = int(total)
            elif sale.dispute_status != "won":
                chargeback = int(total)
    else:
        from app.models.affiliates import AffiliateConversion

        conv = AffiliateConversion.query.filter_by(resource_payment_id=payment.id).first()
        if conv is not None and conv.dispute_status in ("open", "lost"):
            chargeback = int(conv.chargeback_minor or 0)
    refunded = min(charged, max(full, partial, sale_refund))
    return refunded, min(charged - refunded, chargeback)


def _window(start, end):
    end_exclusive = dt.datetime.combine(end + dt.timedelta(days=1), dt.time.min, tzinfo=dt.timezone.utc)
    return dt.datetime.combine(start, dt.time.min, tzinfo=dt.timezone.utc), end_exclusive


def commerce_report(start, end):
    """Platform report for [start, end] (dates, UTC), one block per currency."""
    lo, hi = _window(start, end)
    payments = ResourcePayment.query.filter(ResourcePayment.status.in_(PAID_STATUSES),
                                            ResourcePayment.paid_at >= lo, ResourcePayment.paid_at < hi).all()
    purchases = {p.id: p for p in ResourcePurchase.query.filter(
        ResourcePurchase.id.in_([p.purchase_id for p in payments if p.purchase_id])).all()} if payments else {}
    sales = {s.resource_payment_id: s for s in PartnerSale.query.filter(
        PartnerSale.resource_payment_id.in_([p.id for p in payments])).all()} if payments else {}
    providers = dict(db.session.query(LearningProgram.id, LearningProgram.provider_organization_id).filter(
        LearningProgram.id.in_([p.learning_program_id for p in payments if p.learning_program_id])).all()) \
        if payments else {}
    blocks = {}
    for cur in CURRENCIES:
        blocks[cur] = {
            "currency": cur, "verifiedPayments": 0, "grossMinor": 0,
            "byKind": {k: {"count": 0, "grossMinor": 0} for k in KINDS},
            "listPriceMinor": 0, "discountsMinor": 0, "discountedPayments": 0,
            "refundsMinor": 0, "chargebacksMinor": 0,
            "knownProviderFeesMinor": 0, "unreconciledFeeSales": 0,
            "partnerEarningsMinor": 0, "affiliateCommissionsMinor": 0,
        }
    sale_ids, payment_ids = [], []
    for p in payments:
        if p.currency not in blocks:
            continue
        b = blocks[p.currency]
        kind = payment_kind(p, providers.get(p.learning_program_id))
        amount = int(p.amount_subunits)
        b["verifiedPayments"] += 1
        b["grossMinor"] += amount
        b["byKind"][kind]["count"] += 1
        b["byKind"][kind]["grossMinor"] += amount
        snap = p.discount_snapshot or {}
        if snap.get("discountMinor"):
            b["discountsMinor"] += int(snap["discountMinor"])
            b["discountedPayments"] += 1
        sale = sales.get(p.id)
        refunded, charged_back = payment_returned(p, purchases.get(p.purchase_id), sale)
        b["refundsMinor"] += refunded
        b["chargebacksMinor"] += charged_back
        if sale is not None:
            sale_ids.append(sale.id)
            if sale.fee_status == "reconciled" and sale.fee_minor:
                b["knownProviderFeesMinor"] += int(sale.fee_minor)
            elif sale.fee_status == "unknown":
                b["unreconciledFeeSales"] += 1
        payment_ids.append(p.id)
    for b in blocks.values():
        b["listPriceMinor"] = b["grossMinor"] + b["discountsMinor"]
    from app.models.affiliates import AffiliateConversion
    from app.services.affiliates import desired_commission
    from app.services.partner_sales import desired_partner_total

    if sale_ids:
        for sale in PartnerSale.query.filter(PartnerSale.id.in_(sale_ids)).all():
            if sale.currency in blocks:
                blocks[sale.currency]["partnerEarningsMinor"] += desired_partner_total(sale)
    if payment_ids:
        for conv in AffiliateConversion.query.filter(AffiliateConversion.resource_payment_id.in_(payment_ids)).all():
            if conv.currency in blocks:
                blocks[conv.currency]["affiliateCommissionsMinor"] += desired_commission(conv)
    # Partner earnings are already net of any partner-borne part of a
    # commission, and the whole commission is owed to the affiliate, so WSF
    # keeps net - partner earnings - commission (charged = partner + WSF +
    # commission on every partner sale).
    settlements = _settlement_figures(start, end)
    for cur, b in blocks.items():
        b["netRevenueMinor"] = b["grossMinor"] - b["refundsMinor"] - b["chargebacksMinor"]
        b["wsfRetainedBeforeFeesMinor"] = (b["netRevenueMinor"] - b["partnerEarningsMinor"]
                                           - b["affiliateCommissionsMinor"])
        b.update(settlements[cur])
        b["byKind"] = {kind: money({**row, "currency": cur}) for kind, row in b["byKind"].items()}
        blocks[cur] = money(b)
    return {"period": {"from": start.isoformat(), "to": end.isoformat()}, "currencies": [blocks[c] for c in CURRENCIES],
            "definitions": _definitions()}


def outstanding_by_currency(now=None):
    """All time, as of now: still owed to partners and affiliates (manual
    settlement only) and the amounts to recover, per currency."""
    from app.models.affiliates import AffiliateConversion
    from app.services.affiliates import conversion_position
    from app.services.partner_sales import sale_position

    out = {c: {"partnersOwedMinor": 0, "affiliatesOwedMinor": 0, "recoveryDueMinor": 0, "recoveryDueCount": 0}
           for c in CURRENCIES}
    for sale in PartnerSale.query.all():
        pos = sale_position(sale, now)
        if sale.currency not in out or pos["providerSettled"]:
            continue
        if pos["owed"] > 0:
            out[sale.currency]["partnersOwedMinor"] += pos["owed"]
        elif pos["owed"] < 0:
            out[sale.currency]["recoveryDueMinor"] -= pos["owed"]
            out[sale.currency]["recoveryDueCount"] += 1
    for conv in AffiliateConversion.query.all():
        pos = conversion_position(conv, now)
        if conv.currency not in out:
            continue
        if pos["owed"] > 0:
            out[conv.currency]["affiliatesOwedMinor"] += pos["owed"]
        elif pos["owed"] < 0:
            out[conv.currency]["recoveryDueMinor"] -= pos["owed"]
            out[conv.currency]["recoveryDueCount"] += 1
    return out


def _settlement_figures(start, end):
    out = {c: {"settlementsPaidMinor": 0, "settlementsPaidCount": 0, "recoveriesReceivedMinor": 0,
               "recoveriesReceivedCount": 0} for c in CURRENCIES}
    for cur, kind, total, count in db.session.query(
            Settlement.currency, Settlement.kind, func.sum(Settlement.amount_minor), func.count(Settlement.id)) \
            .filter(Settlement.paid_on >= start, Settlement.paid_on <= end) \
            .group_by(Settlement.currency, Settlement.kind):
        if cur in out:
            prefix = "settlementsPaid" if kind == "settlement" else "recoveriesReceived"
            out[cur][prefix + "Minor"], out[cur][prefix + "Count"] = int(total or 0), int(count)
    for cur, row in outstanding_by_currency().items():
        out[cur].update(row)
    return out


def _definitions():
    return {
        "grossMinor": "Amounts customers paid on provider-verified payments in the period (pending, failed and "
                      "abandoned checkouts are excluded).",
        "netRevenueMinor": "Gross minus recorded refunds and chargebacks not won.",
        "partnerEarningsMinor": "Partner shares of these sales under each sale's agreement snapshot, after refunds, "
                                "chargebacks and reconciled deductions. Owed to partners; not WSF revenue.",
        "affiliateCommissionsMinor": "Affiliate commissions on these sales, after refunds, chargebacks and "
                                     "rejections. Owed to affiliates; not WSF revenue.",
        "wsfRetainedBeforeFeesMinor": "Net revenue minus partner earnings and affiliate commissions (a "
                                      "partner-borne commission is already out of the partner's earnings), "
                                      "before payment-provider fees.",
        "knownProviderFeesMinor": "Provider fees staff have reconciled on partner sales; other fees are not known "
                                  "to the platform.",
        "settlementsPaidMinor": "Manual payments to partners and affiliates recorded with a date paid in the "
                                "period.",
        "partnersOwedMinor": "Partner earnings not yet settled (all time, as of today; includes earnings still "
                             "held).",
        "affiliatesOwedMinor": "Affiliate commissions not yet paid (all time, as of today; includes held ones).",
        "recoveryDueMinor": "Amounts already paid out on sales that were later refunded or charged back, to "
                            "recover from the partner or affiliate. WSF does not assume the provider recovers them.",
    }


# ---------------------------------------------------------------- D7.3 reconciliation

def _issue(check, severity, message, **ref):
    return {"check": check, "severity": severity, "message": message, **ref}


def reconciliation(now=None):
    """Discrepancies across payments, purchases, entitlements, discounts,
    affiliate conversions, partner sales, refunds and settlements. Every
    item names the record; nothing is changed."""
    from app.models.affiliates import AffiliateConversion
    from app.models.bundles import BundleGrant
    from app.models.discounts import DiscountRedemption
    from app.services.affiliates import conversion_position
    from app.services.partner_sales import sale_position

    now = now or _now()
    issues = []
    paid = ResourcePayment.query.filter(ResourcePayment.status.in_(PAID_STATUSES)).all()
    for p in paid:
        ref = {"paymentReference": p.reference, "currency": p.currency}
        if p.status == "verified" and (p.verified_at or p.updated_at) and (p.verified_at or p.updated_at) < now - STALE_VERIFIED:
            issues.append(_issue("verified_without_access", "high",
                                 "Verified payment has not been delivered (no purchase or access yet).", **ref))
        if p.status == "consumed" and not p.purchase_id:
            issues.append(_issue("verified_without_access", "high", "Consumed payment has no purchase record.", **ref))
        elif p.status == "consumed" and p.course_bundle_id and \
                BundleGrant.query.filter_by(purchase_id=p.purchase_id).first() is None:
            issues.append(_issue("verified_without_access", "high", "Bundle purchase has no course grants.", **ref))
        if (p.provider_snapshot or {}).get("reconciliation_required"):
            issues.append(_issue("provider_mismatch", "high", "Provider reported a different amount or currency: "
                                 + ", ".join((p.provider_snapshot or {}).get("mismatches") or []), **ref))
        snap = p.discount_snapshot or {}
        if snap:
            if snap.get("currency") != p.currency:
                issues.append(_issue("incorrect_currency", "high", "Discount snapshot currency differs.", **ref))
            if snap.get("payableMinor") is not None and int(snap["payableMinor"]) != int(p.amount_subunits):
                issues.append(_issue("incorrect_amount", "high", "Discounted amount differs from the amount charged.",
                                     **ref))
            red = DiscountRedemption.query.filter_by(resource_payment_id=p.id).first()
            if red is None or (p.status == "consumed" and red.status not in ("redeemed", "refunded")):
                issues.append(_issue("discount_redemption", "medium", "Discount redemption missing or not redeemed.",
                                     **ref))
        sale = PartnerSale.query.filter_by(resource_payment_id=p.id).first()
        if p.commercial_snapshot and p.status == "consumed" and sale is None:
            issues.append(_issue("missing_partner_sale", "high", "Partner course payment has no partner sale.", **ref))
        if sale is not None:
            if sale.currency != p.currency:
                issues.append(_issue("incorrect_currency", "high", "Partner sale currency differs.", **ref))
            if int(sale.charged_minor) != int(p.amount_subunits):
                issues.append(_issue("incorrect_amount", "high", "Partner sale amount differs from the payment.",
                                     **ref))
            pos = sale_position(sale, now)
            if pos["owed"] < 0:
                issues.append(_issue("recovery_due", "medium",
                                     "The partner was paid more than this sale now earns (refund or chargeback "
                                     "after settlement). Recover it and record the recovery.", **ref))
            if pos["providerSettled"] and pos["settled"]:
                issues.append(_issue("duplicate_settlement", "high",
                                     "A sale settled by the payment provider was also settled manually.", **ref))
            purchase = db.session.get(ResourcePurchase, p.purchase_id) if p.purchase_id else None
            if purchase is not None and purchase.status == "refunded" and \
                    SaleAdjustment.query.filter_by(sale_id=sale.id, kind="refund").first() is None:
                issues.append(_issue("unreconciled_refund", "medium",
                                     "Access was refunded but no refund is recorded on the partner sale.", **ref))
        conv = AffiliateConversion.query.filter_by(resource_payment_id=p.id).first()
        if conv is not None:
            if conv.currency != p.currency or int(conv.charged_minor) != int(p.amount_subunits):
                issues.append(_issue("incorrect_amount", "high", "Affiliate conversion differs from the payment.",
                                     **ref))
            if conversion_position(conv, now)["owed"] < 0:
                issues.append(_issue("recovery_due", "medium",
                                     "The affiliate was paid more than this conversion now earns (refund, "
                                     "chargeback or rejection after payment). Recover it and record the recovery.",
                                     **ref))
    # Access without a valid source: active purchases whose payment isn't paid.
    for purchase in ResourcePurchase.query.filter_by(status="active").all():
        pay = ResourcePayment.query.filter_by(purchase_id=purchase.id).first()
        if pay is not None and pay.status not in PAID_STATUSES:
            issues.append(_issue("access_without_source", "high", "Active purchase linked to an unpaid payment.",
                                 purchaseId=purchase.id, paymentReference=pay.reference))
    # Refunds of non-partner sales recorded only on the access side are fine;
    # partial refunds larger than the payment are not.
    for purchase_id, total in db.session.query(PurchasePartialRefund.purchase_id,
                                               func.sum(PurchasePartialRefund.amount_minor)) \
            .group_by(PurchasePartialRefund.purchase_id):
        pay = ResourcePayment.query.filter_by(purchase_id=purchase_id).first()
        if pay is not None and int(total) > int(pay.amount_subunits):
            issues.append(_issue("unreconciled_refund", "high", "Partial refunds exceed the amount paid.",
                                 purchaseId=purchase_id, paymentReference=pay.reference))
    # Settlement records must match what they marked as settled.
    for row in Settlement.query.all():
        total = sum(int(i.get("amountMinor") or 0) for i in (row.items or []))
        if abs(total) != int(row.amount_minor) or (total > 0) != (row.kind == "settlement"):
            issues.append(_issue("settlement_mismatch", "high", "Settlement amount differs from its records.",
                                 settlementId=row.id, currency=row.currency))
    counts = {}
    for item in issues:
        counts[item["check"]] = counts.get(item["check"], 0) + 1
    return {"checkedPayments": len(paid), "issues": issues, "counts": counts, "checkedAt": now.isoformat()}
