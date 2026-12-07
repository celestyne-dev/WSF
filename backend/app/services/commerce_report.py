"""Batch D7.2 / D7.3: platform commerce report and reconciliation.

Read-only. Nothing here writes, repairs or moves money: discrepancies are
listed for staff, who correct them through the existing explicit, audited
and idempotent workflows (re-verify a payment, record a refund adjustment,
post a manual ledger adjustment, cancel a payout).

Every figure is per currency (KES and USD are never added together), in
integer minor units. Definitions (also in COMMERCE_REPORTING.md):

* Gross transaction volume: amounts customers actually paid on payments the
  provider verified (status verified or consumed) in the period, by paid_at.
  Pending, failed and abandoned checkouts are never counted.
* Returned: per payment, the larger of the recorded full refund, the sum of
  partial refunds and the partner-sale refund adjustments (the same payment
  is never counted twice), plus chargebacks not won.
* Partner earnings and affiliate commissions: what the append-only ledger
  holds for sales in the period, net of reversals. They are obligations to
  third parties, not WSF revenue.
* WSF net retained before provider fees: gross - returned - partner earnings
  - affiliate commissions. Known provider fees are shown separately (only
  where reconciled); WSF's own fees are not known to the platform.
* Payouts: completed payouts (by completion date) and the balances still
  owed (pending, eligible, reserved). A pending or approved payout is never
  shown as paid.
"""
import datetime as dt

from sqlalchemy import func

from app.extensions import db
from app.models.bundles import PurchasePartialRefund
from app.models.finance import LedgerEntry, PartnerSale, Payout, SaleAdjustment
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
    if sale_ids:
        for cur, total in db.session.query(LedgerEntry.currency, func.sum(LedgerEntry.amount_minor)).filter(
                LedgerEntry.party_type == "partner", LedgerEntry.sale_id.in_(sale_ids),
                LedgerEntry.entry_type.notin_(("payout_reserved", "payout_released", "payout_completed",
                                               "manual_adjustment", "adjustment_reversal"))) \
                .group_by(LedgerEntry.currency):
            if cur in blocks:
                blocks[cur]["partnerEarningsMinor"] = int(total or 0)
    if payment_ids:
        from app.models.affiliates import AffiliateConversion

        conv_ids = [c.id for c in AffiliateConversion.query.filter(
            AffiliateConversion.resource_payment_id.in_(payment_ids)).all()]
        if conv_ids:
            for cur, total in db.session.query(LedgerEntry.currency, func.sum(LedgerEntry.amount_minor)).filter(
                    LedgerEntry.party_type == "affiliate", LedgerEntry.affiliate_conversion_id.in_(conv_ids)) \
                    .group_by(LedgerEntry.currency):
                if cur in blocks:
                    blocks[cur]["affiliateCommissionsMinor"] = int(total or 0)
    # Partner earnings in the ledger are already net of any partner-borne part
    # of a commission, and the whole commission is owed to the affiliate, so
    # WSF keeps net - partner earnings - commission (charged = partner + WSF
    # + commission on every partner sale).
    payouts = _payout_figures(lo, hi)
    for cur, b in blocks.items():
        b["netRevenueMinor"] = b["grossMinor"] - b["refundsMinor"] - b["chargebacksMinor"]
        b["wsfRetainedBeforeFeesMinor"] = (b["netRevenueMinor"] - b["partnerEarningsMinor"]
                                           - b["affiliateCommissionsMinor"])
        b.update(payouts[cur])
        b["byKind"] = {kind: money({**row, "currency": cur}) for kind, row in b["byKind"].items()}
        blocks[cur] = money(b)
    return {"period": {"from": start.isoformat(), "to": end.isoformat()}, "currencies": [blocks[c] for c in CURRENCIES],
            "definitions": _definitions()}


def _payout_figures(lo, hi):
    out = {c: {"payoutsCompletedMinor": 0, "payoutsCompletedCount": 0, "payoutsInProgressMinor": 0,
               "payoutsInProgressCount": 0, "obligationsOutstandingMinor": 0} for c in CURRENCIES}
    for cur, total, count in db.session.query(Payout.currency, func.sum(Payout.amount_minor), func.count(Payout.id)) \
            .filter(Payout.status == "completed", Payout.completed_at >= lo, Payout.completed_at < hi) \
            .group_by(Payout.currency):
        if cur in out:
            out[cur]["payoutsCompletedMinor"], out[cur]["payoutsCompletedCount"] = int(total or 0), int(count)
    for cur, total, count in db.session.query(Payout.currency, func.sum(Payout.amount_minor), func.count(Payout.id)) \
            .filter(Payout.status.in_(("proposed", "approved"))).group_by(Payout.currency):
        if cur in out:
            out[cur]["payoutsInProgressMinor"], out[cur]["payoutsInProgressCount"] = int(total or 0), int(count)
    # Everything still owed to partners and affiliates (all time, today).
    for cur, total in db.session.query(LedgerEntry.currency, func.sum(LedgerEntry.amount_minor)) \
            .group_by(LedgerEntry.currency):
        if cur in out:
            out[cur]["obligationsOutstandingMinor"] = int(total or 0)
    return out


def _definitions():
    return {
        "grossMinor": "Amounts customers paid on provider-verified payments in the period (pending, failed and "
                      "abandoned checkouts are excluded).",
        "netRevenueMinor": "Gross minus recorded refunds and chargebacks not won.",
        "partnerEarningsMinor": "Partner shares in the ledger for these sales, after refund and fee adjustments. "
                                "Owed to partners; not WSF revenue.",
        "affiliateCommissionsMinor": "Affiliate commissions in the ledger for these sales, after reversals. Owed "
                                     "to affiliates; not WSF revenue.",
        "wsfRetainedBeforeFeesMinor": "Net revenue minus partner earnings and affiliate commissions (a "
                                      "partner-borne commission is already out of the partner's earnings), "
                                      "before payment-provider fees.",
        "knownProviderFeesMinor": "Provider fees staff have reconciled on partner sales; other fees are not known "
                                  "to the platform.",
        "obligationsOutstandingMinor": "Everything recorded as owed to partners and affiliates and not yet paid "
                                       "(all time, as of today).",
    }


# ---------------------------------------------------------------- D7.3 reconciliation

def _issue(check, severity, message, **ref):
    return {"check": check, "severity": severity, "message": message, **ref}


def reconciliation(now=None):
    """Discrepancies across payments, purchases, entitlements, discounts,
    affiliate conversions, the partner ledger, refunds and payouts. Every
    item names the record; nothing is changed."""
    from app.models.affiliates import Affiliate, AffiliateConversion
    from app.models.bundles import BundleGrant
    from app.models.discounts import DiscountRedemption
    from app.models.partners import PartnerProfile
    from app.services.affiliates import affiliate_balances
    from app.services.ledger import partner_balances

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
            issues.append(_issue("missing_partner_ledger", "high", "Partner course payment has no partner sale.", **ref))
        if sale is not None:
            if sale.currency != p.currency:
                issues.append(_issue("incorrect_currency", "high", "Partner sale currency differs.", **ref))
            if int(sale.charged_minor) != int(p.amount_subunits):
                issues.append(_issue("incorrect_amount", "high", "Partner sale amount differs from the payment.",
                                     **ref))
            allocations = LedgerEntry.query.filter_by(sale_id=sale.id, entry_type="sale_allocation").count()
            if allocations == 0:
                issues.append(_issue("missing_partner_ledger", "high", "Partner sale has no ledger allocation.", **ref))
            elif allocations > 1:
                issues.append(_issue("duplicate_revenue", "high", "Partner sale allocated more than once.", **ref))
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
            if LedgerEntry.query.filter_by(affiliate_conversion_id=conv.id,
                                           entry_type="commission_allocation").count() > 1:
                issues.append(_issue("duplicate_revenue", "high", "Commission allocated more than once.", **ref))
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
    # Duplicate payouts: the same external reference completed twice for a party.
    for party_type, party_id, reference, count in db.session.query(
            Payout.party_type, Payout.party_id, Payout.external_reference, func.count(Payout.id)).filter(
            Payout.status == "completed", Payout.external_reference.isnot(None)) \
            .group_by(Payout.party_type, Payout.party_id, Payout.external_reference).having(func.count(Payout.id) > 1):
        issues.append(_issue("duplicate_payout", "high", f"{count} completed payouts share one reference.",
                             partyType=party_type, partyId=party_id, externalReference=reference))
    # Negative or inconsistent balances.
    parties = db.session.query(LedgerEntry.party_type, LedgerEntry.party_id, LedgerEntry.currency).distinct().all()
    for party_type, party_id, currency in parties:
        if party_type == "partner" and db.session.get(PartnerProfile, party_id) is not None:
            bal = partner_balances(party_id, currency, now)
        elif party_type == "affiliate" and db.session.get(Affiliate, party_id) is not None:
            bal = affiliate_balances(party_id, currency, now)
        else:
            continue
        if bal.get("negativeBalanceMinor", 0) < 0 or bal.get("reservedMinor", 0) < 0:
            issues.append(_issue("negative_balance", "high", "Balance is negative (more paid or reserved than earned).",
                                 partyType=party_type, partyId=party_id, currency=currency))
    counts = {}
    for item in issues:
        counts[item["check"]] = counts.get(item["check"], 0) + 1
    return {"checkedPayments": len(paid), "issues": issues, "counts": counts, "checkedAt": now.isoformat()}
