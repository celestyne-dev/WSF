"""Batch D1b (simplified): partner revenue recognition and derived earnings.

Calculation (integers in the sale currency's minor units; see
PARTNER_FINANCIAL_OPERATIONS.md for the full rules):

  charged          = list_price - discount (verified by Paystack; else no sale)
  deductions       = actual fee and/or tax, ONLY when the agreement lists them
                     and ONLY once known (unknown -> earnings held, never 0)
  partner base  E  = floor((charged - known deductions) * partner_bps / 10000)
                     - partner part of any affiliate commission
  WSF keeps the rest, including every rounding remainder.

Refunds and chargebacks are cumulative: after a total R has gone back to
the customer, the partner's reversal for that sale is rule(E, R) (pro rata
floor, or "wsf"/"partner" absorbs first). The partner's earnings on a sale
are always RE-DERIVED from the sale snapshot and its recorded refunds and
chargebacks (desired_partner_total); nothing is posted to a ledger, so
rounding never drifts and a full refund reverses exactly E.

Settlement (settlements.py) compares those earnings with the sale's
`settled_minor`: positive = still owed to the partner, negative = an amount
paid out that must be recovered (e.g. a refund after settlement).

Idempotency: one PartnerSale per payment (unique) and one SaleAdjustment
per (sale, kind, external reference). A webhook and a direct verification
of the same payment therefore recognise it once.
"""
import datetime as dt

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.finance import PartnerSale, SaleAdjustment
from app.models.partners import BPS_TOTAL
from app.services.audit import log_action
from app.utils.responses import ApiError

def _now():
    return dt.datetime.now(dt.timezone.utc)


def _int(value, field, allow_zero=True):
    if isinstance(value, bool) or not isinstance(value, int) or value < 0 or (value == 0 and not allow_zero):
        raise ApiError(f"{field} must be a whole number of minor units{' above zero' if not allow_zero else ''}.",
                       422, code="validation_error")
    return value


# --- the partner's desired total for one sale --------------------------------------------------------

def _known_deductions(sale):
    deductions = set((sale.terms_snapshot or {}).get("deductions") or [])
    total = 0
    if "processing_fee" in deductions and sale.fee_status == "reconciled":
        total += sale.fee_minor or 0
    if "tax" in deductions and sale.tax_status == "reconciled":
        total += sale.tax_minor or 0
    return total


def partner_base(sale):
    """E: the partner's earnings for this sale before refunds/chargebacks."""
    bps = sale.terms_snapshot["partnerShareBps"]
    net = max(0, sale.charged_minor - _known_deductions(sale))
    base = net * bps // BPS_TOTAL
    commission = sale.affiliate_commission_minor or 0
    bearer = sale.affiliate_commission_bearer
    if commission:
        if bearer == "partner":
            base -= commission
        elif bearer == "shared":
            base -= commission * bps // BPS_TOTAL
    return max(0, base)


def _reversal(rule, base, charged, returned):
    """How much of the partner's base a cumulative customer return reverses."""
    if returned <= 0:
        return 0
    if rule == "partner":   # the partner's earnings absorb the return first
        return min(returned, base)
    if rule == "wsf":       # WSF's portion absorbs first; the partner covers any remainder
        return min(base, max(0, returned - (charged - base)))
    return base * returned // charged  # pro_rata (floor; remainder stays with WSF)


def _returned(sale, kind):
    total = db.session.query(func.coalesce(func.sum(SaleAdjustment.amount_minor), 0)).filter(
        SaleAdjustment.sale_id == sale.id, SaleAdjustment.kind == kind).scalar()
    if kind == "chargeback" and sale.dispute_status == "won":
        return 0
    return int(total)


def desired_partner_total(sale):
    terms = sale.terms_snapshot
    base = partner_base(sale)
    refund_rev = _reversal(terms.get("refundResponsibility") or "pro_rata", base, sale.charged_minor,
                           _returned(sale, "refund"))
    cb_rev = _reversal(terms.get("chargebackResponsibility") or "pro_rata", base, sale.charged_minor,
                       _returned(sale, "chargeback"))
    return base - min(base, refund_rev + cb_rev)


# --- recognition ----------------------------------------------------------------------------------

def recognize_partner_sale(payment):
    """Called inside consume_verified_resource_payment()'s locked
    transaction (the caller commits). Returns the PartnerSale (new or the
    one already recorded for this payment), or None when the payment
    carries no partner snapshot. Never raises for a replay."""
    snapshot = payment.commercial_snapshot or {}
    if snapshot.get("kind") != "partner_sale":
        return None
    existing = PartnerSale.query.filter_by(resource_payment_id=payment.id).first()
    if existing is not None:
        return existing
    terms = snapshot["terms"]
    charged = payment.amount_subunits
    list_price, discount = int(snapshot["listPriceMinor"]), int(snapshot.get("discountMinor") or 0)
    if charged != list_price - discount:
        # Never recognise an amount that doesn't match the server price.
        raise ApiError("Partner sale amount does not match its snapshot.", 409, code="reconciliation_required")
    deductions = set(terms.get("deductions") or [])
    fee = (payment.provider_snapshot or {}).get("fees")
    fee = fee if isinstance(fee, int) and not isinstance(fee, bool) and 0 <= fee <= charged else None
    commission = int(snapshot.get("affiliateCommissionMinor") or 0)
    recognized = payment.paid_at or payment.verified_at or _now()
    sale = PartnerSale(
        resource_payment_id=payment.id, payment_reference=payment.reference, partner_id=terms["partnerId"],
        agreement_id=terms["agreementId"], agreement_version=terms["version"], terms_snapshot=terms,
        learning_program_id=snapshot["programId"], currency=payment.currency, list_price_minor=list_price,
        discount_minor=discount, charged_minor=charged, affiliate_commission_minor=commission,
        affiliate_commission_bearer=terms.get("affiliateCommissionBearer") if commission else None,
        fee_status=("reconciled" if fee is not None else "unknown") if "processing_fee" in deductions
        else "not_deducted",
        fee_minor=fee, tax_status="unknown" if "tax" in deductions else "not_deducted",
        partner_share_minor=0, wsf_share_minor=0, recognized_at=recognized,
        available_at=recognized + dt.timedelta(days=terms.get("holdingDays") or 0),
    )
    # The recorded split is of the amount charged (before any deduction
    # still to be reconciled); a reconciled fee/tax lowers the derived earnings.
    gross_partner = charged * terms["partnerShareBps"] // BPS_TOTAL
    if commission:
        bearer = sale.affiliate_commission_bearer
        partner_part = commission if bearer == "partner" else (
            commission * terms["partnerShareBps"] // BPS_TOTAL if bearer == "shared" else 0)
        gross_partner = max(0, gross_partner - partner_part)
    sale.partner_share_minor = gross_partner
    sale.wsf_share_minor = charged - commission - gross_partner
    try:
        with db.session.begin_nested():
            db.session.add(sale)
    except IntegrityError:
        return PartnerSale.query.filter_by(resource_payment_id=payment.id).one()
    return sale


# --- reconciliation (staff) -----------------------------------------------------------------------

def _locked_sale(sale_id):
    sale = PartnerSale.query.with_for_update().populate_existing().filter_by(id=sale_id).one_or_none()
    if sale is None:
        raise ApiError("Sale not found.", 404, code="not_found")
    return sale


def reconcile_deduction(sale_id, kind, amount_minor, actor, reference=None):
    """Records the actual processing fee or tax for a sale (only when the
    agreement lists it and it is still unknown). The partner's earnings
    follow automatically (they are derived)."""
    sale = _locked_sale(sale_id)
    amount_minor = _int(amount_minor, "amountMinor")
    if amount_minor > sale.charged_minor:
        raise ApiError("The amount can't exceed what was charged.", 422, code="validation_error")
    deduction = "processing_fee" if kind == "fee" else "tax"
    if deduction not in (sale.terms_snapshot.get("deductions") or []):
        raise ApiError("This sale's agreement doesn't deduct this item.", 409, code="not_deductible")
    status_attr, amount_attr = (f"{kind}_status", f"{kind}_minor")
    if getattr(sale, status_attr) == "reconciled":
        db.session.rollback()
        raise ApiError("Already reconciled. Any correction is settled with the partner outside WSF.", 409,
                       code="already_reconciled")
    setattr(sale, amount_attr, amount_minor)
    setattr(sale, status_attr, "reconciled")
    db.session.commit()
    log_action(actor, f"partner_sale.{kind}_reconciled", "PartnerSale", sale.id,
               changes={"amountMinor": amount_minor, "reference": reference})
    return sale


def refundable_minor(sale):
    returned = int(db.session.query(func.coalesce(func.sum(SaleAdjustment.amount_minor), 0)).filter(
        SaleAdjustment.sale_id == sale.id).scalar())
    if sale.dispute_status == "won":
        returned -= _returned_raw(sale, "chargeback")
    return sale.charged_minor - returned


def _returned_raw(sale, kind):
    return int(db.session.query(func.coalesce(func.sum(SaleAdjustment.amount_minor), 0)).filter(
        SaleAdjustment.sale_id == sale.id, SaleAdjustment.kind == kind).scalar())


def record_sale_adjustment(sale_id, *, kind, amount_minor, external_reference, reason, actor):
    """A refund or chargeback already made outside WSF. Never moves money.
    The same external reference twice is a replay (returns the first)."""
    if kind not in ("refund", "chargeback"):
        raise ApiError("kind must be refund or chargeback.", 422, code="validation_error")
    amount_minor = _int(amount_minor, "amountMinor", allow_zero=False)
    ref = (external_reference or "").strip()[:120] if isinstance(external_reference, str) else ""
    if not ref:
        raise ApiError("Give the provider's refund or dispute reference.", 422, code="validation_error")
    sale = _locked_sale(sale_id)
    existing = SaleAdjustment.query.filter_by(sale_id=sale.id, kind=kind, external_reference=ref).first()
    if existing is not None:
        db.session.commit()
        return existing, False
    if kind == "chargeback" and sale.dispute_status != "none":
        db.session.rollback()
        raise ApiError("This sale already has a chargeback on record.", 409, code="dispute_exists")
    if amount_minor > refundable_minor(sale):
        db.session.rollback()
        raise ApiError("This is more than the amount still refundable on this sale.", 422,
                       code="exceeds_refundable", errors={"refundableMinor": refundable_minor(sale)})
    adjustment = SaleAdjustment(sale_id=sale.id, kind=kind, amount_minor=amount_minor, currency=sale.currency,
                                external_reference=ref, reason=(reason or "").strip()[:500] or None,
                                recorded_by_id=actor.id if actor else None)
    db.session.add(adjustment)
    if kind == "chargeback":
        sale.dispute_status = "open"
    db.session.commit()
    log_action(actor, f"partner_sale.{kind}_recorded", "PartnerSale", sale.id,
               changes={"amountMinor": amount_minor, "reference": ref})
    return adjustment, True


def resolve_dispute(sale_id, outcome, actor):
    if outcome not in ("won", "lost"):
        raise ApiError("outcome must be won or lost.", 422, code="validation_error")
    sale = _locked_sale(sale_id)
    if sale.dispute_status != "open":
        db.session.rollback()
        raise ApiError("This sale has no open chargeback.", 409, code="no_open_dispute")
    sale.dispute_status = outcome
    db.session.commit()
    log_action(actor, f"partner_sale.chargeback_{outcome}", "PartnerSale", sale.id)
    return sale


# --- derived figures -----------------------------------------------------------------------------

def sale_hold_reason(sale, now=None):
    """Why a sale's earnings can't be settled yet, or None."""
    now = now or _now()
    if sale.dispute_status == "open":
        return "open_chargeback"
    if sale.fee_status == "unknown":
        return "fee_unknown"
    if sale.tax_status == "unknown":
        return "tax_unknown"
    if sale.available_at > now:
        return "holding_period"
    return None


def provider_settled(sale):
    """True when Paystack settles the partner's share itself (split
    settlement). Such a sale is never manually payable. No sale can have
    this today: agreements refuse the method until it is confirmed."""
    return (sale.terms_snapshot or {}).get("settlementMethod", "manual") != "manual"


def sale_position(sale, now=None):
    """Earned / settled / owed for one sale. owed < 0 = recovery due."""
    earned = desired_partner_total(sale)
    settled = int(sale.settled_minor or 0)
    return {"earned": earned, "settled": settled, "owed": earned - settled,
            "hold": sale_hold_reason(sale, now), "providerSettled": provider_settled(sale)}
