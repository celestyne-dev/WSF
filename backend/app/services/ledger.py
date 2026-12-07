"""Batch D1b: partner revenue recognition and the append-only ledger.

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
floor, or "wsf"/"partner" absorbs first). Every event re-derives the
partner's desired total for the sale and posts only the difference, so
rounding never drifts and a full refund reverses exactly E.

Idempotency: one PartnerSale per payment (unique), and a unique
idempotency key on every ledger entry. A webhook and a direct verification
of the same payment therefore recognise it once.
"""
import datetime as dt

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.finance import LedgerEntry, PartnerSale, SaleAdjustment
from app.models.partners import BPS_TOTAL
from app.services.audit import log_action
from app.utils.responses import ApiError

SALE_ENTRY_TYPES = ("sale_allocation", "fee_adjustment", "tax_adjustment", "refund_adjustment",
                    "chargeback_adjustment", "chargeback_reversal")


def _now():
    return dt.datetime.now(dt.timezone.utc)


def _int(value, field, allow_zero=True):
    if isinstance(value, bool) or not isinstance(value, int) or value < 0 or (value == 0 and not allow_zero):
        raise ApiError(f"{field} must be a whole number of minor units{' above zero' if not allow_zero else ''}.",
                       422, code="validation_error")
    return value


# --- posting --------------------------------------------------------------------------------------

def post_entry(*, party_type, party_id, currency, entry_type, idempotency_key, amount_minor=0, reserved_minor=0,
               sale=None, adjustment=None, payout_id=None, source_reference=None, memo=None, actor=None,
               reverses_entry_id=None, affiliate_conversion_id=None):
    """Adds one ledger entry in the current transaction. Returns the entry,
    or the EXISTING entry when this idempotency key was already posted (a
    replay is a no-op, never a second entry). Zero-effect entries are
    skipped (returns None)."""
    if amount_minor == 0 and reserved_minor == 0:
        return None
    existing = LedgerEntry.query.filter_by(idempotency_key=idempotency_key).first()
    if existing is not None:
        return existing
    entry = LedgerEntry(party_type=party_type, party_id=party_id, currency=currency, entry_type=entry_type,
                        amount_minor=amount_minor, reserved_minor=reserved_minor,
                        sale_id=sale.id if sale is not None else None,
                        adjustment_id=adjustment.id if adjustment is not None else None, payout_id=payout_id,
                        source_reference=source_reference, memo=(memo or None) and memo[:500],
                        source="staff" if actor is not None else "system",
                        created_by_id=actor.id if actor is not None else None, reverses_entry_id=reverses_entry_id,
                        idempotency_key=idempotency_key, affiliate_conversion_id=affiliate_conversion_id)
    try:
        with db.session.begin_nested():
            db.session.add(entry)
    except IntegrityError:
        return LedgerEntry.query.filter_by(idempotency_key=idempotency_key).one()
    return entry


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


def posted_partner_total(sale):
    return int(db.session.query(func.coalesce(func.sum(LedgerEntry.amount_minor), 0)).filter(
        LedgerEntry.sale_id == sale.id, LedgerEntry.party_type == "partner",
        LedgerEntry.entry_type.in_(SALE_ENTRY_TYPES)).scalar())


def _retrue(sale, entry_type, key, **kw):
    delta = desired_partner_total(sale) - posted_partner_total(sale)
    return post_entry(party_type="partner", party_id=sale.partner_id, currency=sale.currency, entry_type=entry_type,
                      amount_minor=delta, idempotency_key=key, sale=sale,
                      source_reference=kw.pop("source_reference", sale.payment_reference), **kw)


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
    # still to be reconciled); later fee/tax entries adjust the ledger.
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
    post_entry(party_type="partner", party_id=sale.partner_id, currency=sale.currency,
               entry_type="sale_allocation", amount_minor=sale.partner_share_minor,
               idempotency_key=f"sale:{payment.reference}:partner", sale=sale,
               source_reference=payment.reference, memo=f"Agreement {terms['reference']} v{terms['version']}")
    if sale.fee_status == "reconciled":
        _retrue(sale, "fee_adjustment", f"sale:{payment.reference}:fee")
    return sale


# --- reconciliation (staff) -----------------------------------------------------------------------

def _locked_sale(sale_id):
    sale = PartnerSale.query.with_for_update().populate_existing().filter_by(id=sale_id).one_or_none()
    if sale is None:
        raise ApiError("Sale not found.", 404, code="not_found")
    return sale


def reconcile_deduction(sale_id, kind, amount_minor, actor, reference=None):
    """Records the actual processing fee or tax for a sale (only when the
    agreement lists it and it is still unknown) and posts the partner's
    adjustment."""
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
        raise ApiError("Already reconciled. Correct it with a manual adjustment.", 409, code="already_reconciled")
    setattr(sale, amount_attr, amount_minor)
    setattr(sale, status_attr, "reconciled")
    db.session.flush()
    _retrue(sale, f"{kind}_adjustment", f"sale:{sale.payment_reference}:{kind}",
            memo=f"{deduction} reconciled{': ' + reference if reference else ''}", actor=actor)
    db.session.commit()
    log_action(actor, f"partner_sale.{kind}_reconciled", "PartnerSale", sale.id, changes={"amountMinor": amount_minor})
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
    db.session.flush()
    _retrue(sale, f"{kind}_adjustment", f"adjustment:{adjustment.id}:partner", adjustment=adjustment,
            source_reference=ref, memo=adjustment.reason, actor=actor)
    from app.services.affiliates import on_partner_sale_changed

    on_partner_sale_changed(sale, f"sale_adjustment:{adjustment.id}", f"{kind}_adjustment", actor=actor)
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
    db.session.flush()
    if outcome == "won":
        _retrue(sale, "chargeback_reversal", f"sale:{sale.payment_reference}:chargeback_won", actor=actor)
        from app.services.affiliates import on_partner_sale_changed

        on_partner_sale_changed(sale, "chargeback_won", "chargeback_reversal", actor=actor)
    db.session.commit()
    log_action(actor, f"partner_sale.chargeback_{outcome}", "PartnerSale", sale.id)
    return sale


# --- manual adjustments ---------------------------------------------------------------------------

def _lock_party(party_type, party_id):
    if party_type == "partner":
        from app.models.partners import PartnerProfile

        party = PartnerProfile.query.with_for_update().filter_by(id=party_id).one_or_none()
    else:
        from app.services.affiliates import lock_affiliate

        party = lock_affiliate(party_id)
    if party is None:
        raise ApiError("Not found.", 404, code="not_found")
    return party


def manual_adjustment(*, party_type, party_id, currency, amount_minor, reason, actor, idempotency_key):
    from app.services.partners import SUPPORTED_CURRENCIES

    if isinstance(amount_minor, bool) or not isinstance(amount_minor, int) or amount_minor == 0:
        raise ApiError("amountMinor must be a non-zero whole number (negative reduces the balance).", 422,
                       code="validation_error")
    if currency not in SUPPORTED_CURRENCIES:
        raise ApiError("Unsupported currency.", 422, code="validation_error")
    if not (reason or "").strip():
        raise ApiError("Give a reason for this adjustment.", 422, code="validation_error")
    key = (idempotency_key or "").strip()
    if not key or len(key) > 80:
        raise ApiError("idempotencyKey is required (one per intended adjustment).", 422, code="validation_error")
    _lock_party(party_type, party_id)
    entry = post_entry(party_type=party_type, party_id=party_id, currency=currency, entry_type="manual_adjustment",
                       amount_minor=amount_minor, idempotency_key=f"manual:{party_type}:{party_id}:{key}",
                       memo=reason.strip(), actor=actor)
    if entry.amount_minor != amount_minor or entry.currency != currency or entry.party_id != party_id:
        db.session.rollback()
        raise ApiError("This idempotency key was already used for a different adjustment.", 409, code="conflict")
    db.session.commit()
    log_action(actor, "ledger.manual_adjustment", "LedgerEntry", entry.id,
               changes={"party": f"{party_type}:{party_id}", "currency": currency, "amountMinor": amount_minor})
    return entry


def reverse_adjustment(entry_id, reason, actor):
    entry = db.session.get(LedgerEntry, entry_id)
    if entry is None:
        raise ApiError("Entry not found.", 404, code="not_found")
    if entry.entry_type != "manual_adjustment":
        raise ApiError("Only manual adjustments are reversed this way; sale entries follow their sale.", 409,
                       code="not_reversible")
    if not (reason or "").strip():
        raise ApiError("Give a reason for the reversal.", 422, code="validation_error")
    _lock_party(entry.party_type, entry.party_id)
    reversal = post_entry(party_type=entry.party_type, party_id=entry.party_id, currency=entry.currency,
                          entry_type="adjustment_reversal", amount_minor=-entry.amount_minor,
                          idempotency_key=f"reversal:{entry.id}", reverses_entry_id=entry.id,
                          memo=reason.strip(), actor=actor)
    db.session.commit()
    log_action(actor, "ledger.adjustment_reversed", "LedgerEntry", entry.id, changes={"reversalId": reversal.id})
    return reversal


# --- balances (always derived) --------------------------------------------------------------------

def _held_sales_filter(now):
    return ((PartnerSale.available_at > now) | (PartnerSale.fee_status == "unknown")
            | (PartnerSale.tax_status == "unknown") | (PartnerSale.dispute_status == "open"))


def partner_balances(partner_id, currency, now=None):
    """Every figure for one partner and ONE currency, derived from the
    ledger and the sale snapshots. Nothing here is stored."""
    now = now or _now()
    base = LedgerEntry.query.filter_by(party_type="partner", party_id=partner_id, currency=currency)

    def total(column, *types):
        q = db.session.query(func.coalesce(func.sum(column), 0)).filter(
            LedgerEntry.party_type == "partner", LedgerEntry.party_id == partner_id, LedgerEntry.currency == currency)
        if types:
            q = q.filter(LedgerEntry.entry_type.in_(types))
        return int(q.scalar())

    sales = PartnerSale.query.filter_by(partner_id=partner_id, currency=currency)
    gross = int(sales.with_entities(func.coalesce(func.sum(PartnerSale.charged_minor), 0)).scalar())
    discounts = int(sales.with_entities(func.coalesce(func.sum(PartnerSale.discount_minor), 0)).scalar())
    returned = db.session.query(SaleAdjustment.kind, func.coalesce(func.sum(SaleAdjustment.amount_minor), 0)).join(
        PartnerSale, SaleAdjustment.sale_id == PartnerSale.id).filter(
        PartnerSale.partner_id == partner_id, PartnerSale.currency == currency).group_by(SaleAdjustment.kind).all()
    returned = {k: int(v) for k, v in returned}

    # Positive sale earnings still held (holding period, fee/tax unknown, open dispute).
    held_rows = db.session.query(LedgerEntry.sale_id, func.sum(LedgerEntry.amount_minor)).join(
        PartnerSale, LedgerEntry.sale_id == PartnerSale.id).filter(
        LedgerEntry.party_type == "partner", LedgerEntry.party_id == partner_id, LedgerEntry.currency == currency,
        LedgerEntry.entry_type.in_(SALE_ENTRY_TYPES), _held_sales_filter(now)).group_by(LedgerEntry.sale_id).all()
    held = sum(max(0, int(v)) for _, v in held_rows)
    disputed = int(db.session.query(func.coalesce(func.sum(SaleAdjustment.amount_minor), 0)).join(
        PartnerSale, SaleAdjustment.sale_id == PartnerSale.id).filter(
        PartnerSale.partner_id == partner_id, PartnerSale.currency == currency, SaleAdjustment.kind == "chargeback",
        PartnerSale.dispute_status == "open").scalar())

    outstanding = total(LedgerEntry.amount_minor)
    reserved = total(LedgerEntry.reserved_minor)
    eligible = outstanding - held - reserved
    return {
        "currency": currency,
        "grossSalesMinor": gross,
        "discountsMinor": discounts,
        "refundsMinor": returned.get("refund", 0),
        "chargebacksMinor": returned.get("chargeback", 0),
        "disputedMinor": disputed,
        "earningsMinor": total(LedgerEntry.amount_minor, *SALE_ENTRY_TYPES),
        "deductionAdjustmentsMinor": total(LedgerEntry.amount_minor, "fee_adjustment", "tax_adjustment"),
        "refundAdjustmentsMinor": total(LedgerEntry.amount_minor, "refund_adjustment", "chargeback_adjustment",
                                        "chargeback_reversal"),
        "manualAdjustmentsMinor": total(LedgerEntry.amount_minor, "manual_adjustment", "adjustment_reversal"),
        "pendingMinor": held,
        "reservedMinor": reserved,
        "paidMinor": -total(LedgerEntry.amount_minor, "payout_completed"),
        "outstandingMinor": outstanding,
        "eligibleMinor": max(0, eligible),
        "negativeBalanceMinor": min(0, eligible),
        "entryCount": base.count(),
    }
