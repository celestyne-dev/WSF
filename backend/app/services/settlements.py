"""Batch D1c (simplified): manual settlement of partner and affiliate earnings.

WSF never moves money. Finance staff pay a partner or affiliate outside WSF
(bank transfer, M-Pesa …) and then RECORD it here once, in one step:

  preview  (finance.view)    which records are payable now and the amount,
                             computed by the server from verified sales
  record   (finance.manage)  external reference + date paid + confirmation;
                             the server recomputes the amount under a party
                             lock, refuses if it changed since the preview,
                             stores a Settlement (append-only) and marks
                             each covered record's `settled_minor`

What is owed is DERIVED, never stored as a balance:
  partner sale:         owed = partner_sales.desired_partner_total(sale) - sale.settled_minor
  affiliate conversion: owed = affiliates.desired_commission(conv)       - conv.settled_minor

A record is payable when owed > 0 and nothing holds it (holding period,
unknown fee/tax, open chargeback, affiliate review). A record with owed < 0
was paid out and later refunded or charged back: that amount is a
RECOVERY DUE. Recoveries are netted against what is payable; if the net is
negative the record is a "recovery" (money received back from the party).
WSF never assumes Paystack or anyone else recovers it.

Safeguards: the party row is locked, so two staff members can't settle the
same records twice; the same external reference can't be recorded twice
(unique per currency; the same request replayed returns the first record);
amounts are integers in one currency; KES and USD are never combined.
Sales settled by Paystack itself (split settlement, not yet available)
are never manually payable.
"""
import datetime as dt

from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.finance import Settlement
from app.models.partners import PartnerAgreement, PartnerProfile
from app.services.audit import log_action
from app.services.commerce_activation import is_enabled
from app.utils.responses import ApiError


def _now():
    return dt.datetime.now(dt.timezone.utc)


def _err(message, status=409, code="invalid_transition", **details):
    raise ApiError(message, status, code=code, errors=details or None)


def _text(value, limit):
    return value.strip()[:limit] or None if isinstance(value, str) else None


def _currency(currency):
    from app.services.partners import SUPPORTED_CURRENCIES

    if currency not in SUPPORTED_CURRENCIES:
        _err("Choose KES or USD.", 422, "validation_error")
    return currency


# --- the party -----------------------------------------------------------------------------------

def lock_party(party_type, party_id):
    """Row lock for every settlement step on this party."""
    if party_type == "partner":
        party = PartnerProfile.query.with_for_update().populate_existing().filter_by(id=party_id).one_or_none()
    elif party_type == "affiliate":
        from app.services.affiliates import lock_affiliate

        party = lock_affiliate(party_id)
    else:
        _err("partyType must be partner or affiliate.", 422, "validation_error")
    if party is None:
        _err("Not found.", 404, "not_found")
    return party


def party_name(party_type, party_id):
    if party_type == "partner":
        partner = db.session.get(PartnerProfile, party_id)
        return partner.organization.name if partner else f"Partner {party_id}"
    from app.services.affiliates import affiliate_display_name

    return affiliate_display_name(party_id)


def minimum_payment(party_type, party_id, currency):
    """The agreed minimum for one payment, from the active (else most
    recent) agreement. None = no minimum agreed (never a built-in default)."""
    if party_type == "affiliate":
        from app.services.affiliates import minimum_payout

        return minimum_payout(party_id, currency)
    agreements = PartnerAgreement.query.filter(
        PartnerAgreement.partner_id == party_id,
        PartnerAgreement.status.in_(("active", "suspended", "terminated", "superseded"))) \
        .order_by(PartnerAgreement.activated_at.desc().nullslast(), PartnerAgreement.id.desc()).all()
    for agreement in sorted(agreements, key=lambda a: a.status != "active"):
        value = (agreement.minimum_payout or {}).get(currency)
        if value is not None:
            return int(value)
    return None


def _payment_refusal(party_type, party):
    """Why this party can't be PAID now (recoveries are always allowed)."""
    if party_type == "partner":
        if not is_enabled("partnerPayouts"):
            return "feature_disabled", "Partner settlements are switched off (Settings, Commerce activation)."
        if not party.payout_eligible:
            return "not_payout_eligible", "This partner isn't marked payout-eligible."
        return None
    if not is_enabled("affiliatePayouts"):
        return "feature_disabled", "Affiliate settlements are switched off (Settings, Commerce activation)."
    if party.status != "approved":
        return "affiliate_not_active", f"A {party.status} affiliate can't be paid. Resolve the status first."
    if not party.payout_eligible:
        return "not_payout_eligible", "This affiliate isn't marked payout-eligible."
    return None


# --- positions -----------------------------------------------------------------------------------

def _rows(party_type, party_id, currency, lock=False):
    if party_type == "partner":
        from app.models.finance import PartnerSale

        query = PartnerSale.query.filter_by(partner_id=party_id, currency=currency).order_by(PartnerSale.id)
    else:
        from app.models.affiliates import AffiliateConversion

        query = AffiliateConversion.query.filter_by(affiliate_id=party_id, currency=currency) \
            .order_by(AffiliateConversion.id)
    if lock:
        query = query.with_for_update().populate_existing()
    return query.all()


def positions(party_type, party_id, currency, now=None, lock=False):
    """One entry per sale/conversion: earned, settled, owed, hold."""
    now = now or _now()
    out = []
    if party_type == "partner":
        from app.services.partner_sales import sale_position

        for sale in _rows(party_type, party_id, currency, lock):
            pos = sale_position(sale, now)
            out.append(dict(pos, type="partner_sale", id=sale.id, record=sale, reference=sale.payment_reference))
    else:
        from app.services.affiliates import conversion_position

        for conv in _rows(party_type, party_id, currency, lock):
            pos = conversion_position(conv, now)
            out.append(dict(pos, type="affiliate_conversion", id=conv.id, record=conv,
                            reference=conv.payment_reference))
    return out


def _split(rows):
    payable = [p for p in rows if p["owed"] > 0 and p["hold"] is None and not p["providerSettled"]]
    recover = [p for p in rows if p["owed"] < 0]
    held = [p for p in rows if p["owed"] > 0 and p["hold"] is not None and not p["providerSettled"]]
    return payable, recover, held


def summary(party_type, party_id, currency, now=None):
    """Every settlement figure for one party and ONE currency (derived)."""
    rows = positions(party_type, party_id, currency, now)
    payable, recover, held = _split(rows)
    manual = [p for p in rows if not p["providerSettled"]]
    earned = sum(p["earned"] for p in manual)
    settled = sum(p["settled"] for p in manual)
    net = sum(p["owed"] for p in payable + recover)
    return {
        "currency": currency,
        "recordCount": len(rows),
        "grossSalesMinor": sum(int(p["record"].charged_minor) for p in rows),
        "earnedMinor": earned,
        "settledMinor": settled,
        "outstandingMinor": earned - settled,
        "payableNowMinor": max(0, net),
        "heldMinor": sum(p["owed"] for p in held),
        "recoveryDueMinor": -sum(p["owed"] for p in recover),
        "netDueMinor": net,
    }


def preview(party_type, party_id, currency, now=None):
    """What one settlement recorded right now would cover."""
    _currency(currency)
    rows = positions(party_type, party_id, currency, now)
    payable, recover, held = _split(rows)
    items = payable + recover
    net = sum(p["owed"] for p in items)
    party = db.session.get(PartnerProfile, party_id) if party_type == "partner" else None
    if party_type == "affiliate":
        from app.models.affiliates import Affiliate

        party = db.session.get(Affiliate, party_id)
    if party is None:
        _err("Not found.", 404, "not_found")
    refusal = _payment_refusal(party_type, party) if net > 0 else None
    return {
        "partyType": party_type, "partyId": party_id, "partyName": party_name(party_type, party_id),
        "currency": currency,
        "kind": "settlement" if net > 0 else ("recovery" if net < 0 else None),
        "amountMinor": abs(net),
        "minimumMinor": minimum_payment(party_type, party_id, currency),
        "blockedReason": refusal[1] if refusal else None,
        "items": [{"type": p["type"], "id": p["id"], "reference": p["reference"], "owedMinor": p["owed"]}
                  for p in items],
        "heldMinor": sum(p["owed"] for p in held),
        "heldCount": len(held),
    }


# --- recording -----------------------------------------------------------------------------------

def record_settlement(party_type, party_id, currency, actor, *, external_reference, paid_on, payment_method=None,
                      note=None, expected_amount_minor=None, confirmed=False):
    """Records one completed payment to (or recovery from) a party. Returns
    (settlement, created)."""
    _currency(currency)
    ref = (external_reference or "").strip()[:120] if isinstance(external_reference, str) else ""
    if not ref:
        _err("Enter the external payment reference (bank or M-Pesa transaction id).", 422, "validation_error")
    if confirmed is not True:
        _err("Confirm that the payment was actually made outside WSF.", 422, "confirmation_required")
    try:
        paid_date = dt.date.fromisoformat(str(paid_on))
    except ValueError:
        _err("paidOn must be a date (YYYY-MM-DD).", 422, "validation_error")
    if paid_date > _now().date():
        _err("paidOn can't be in the future.", 422, "validation_error")
    if expected_amount_minor is not None and (isinstance(expected_amount_minor, bool)
                                              or not isinstance(expected_amount_minor, int)):
        _err("expectedAmountMinor must be a whole number.", 422, "validation_error")

    party = lock_party(party_type, party_id)
    existing = Settlement.query.filter_by(currency=currency, external_reference=ref).first()
    if existing is not None:
        db.session.rollback()
        if existing.party_type == party_type and existing.party_id == party_id:
            return existing, False  # replay of the same recording
        _err("This payment reference is already recorded.", 409, "duplicate_reference")

    rows = positions(party_type, party_id, currency, lock=True)
    payable, recover, _held = _split(rows)
    items = payable + recover
    net = sum(p["owed"] for p in items)
    if net == 0:
        db.session.rollback()
        _err("Nothing is payable or recoverable for this party in this currency.", 409, "nothing_to_settle")
    kind = "settlement" if net > 0 else "recovery"
    if kind == "settlement":
        refusal = _payment_refusal(party_type, party)
        if refusal:
            db.session.rollback()
            _err(refusal[1], 409, refusal[0])
        minimum = minimum_payment(party_type, party_id, currency)
        if minimum is not None and net < minimum:
            db.session.rollback()
            _err("That is below the agreed minimum payment.", 422, "below_minimum", minimumMinor=minimum,
                 amountMinor=net)
    if expected_amount_minor is not None and expected_amount_minor != abs(net):
        db.session.rollback()
        _err("The amount changed since you reviewed it (for example a refund or a new sale). Review it again.",
             409, "amount_changed", amountMinor=abs(net))

    for p in items:
        p["record"].settled_minor = int(p["record"].settled_minor or 0) + p["owed"]
    settlement = Settlement(
        kind=kind, party_type=party_type, party_id=party_id, currency=currency, amount_minor=abs(net),
        external_reference=ref, paid_on=paid_date, payment_method=_text(payment_method, 60), note=_text(note, 1000),
        items=[{"type": p["type"], "id": p["id"], "reference": p["reference"], "amountMinor": p["owed"]}
               for p in items],
        recorded_by_id=actor.id)
    db.session.add(settlement)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        _err("This payment reference is already recorded.", 409, "duplicate_reference")
    db.session.commit()
    log_action(actor, f"settlement.{kind}_recorded", "Settlement", settlement.id,
               changes={"party": f"{party_type}:{party_id}", "currency": currency, "amountMinor": abs(net),
                        "reference": ref, "paidOn": str(paid_date), "records": len(items)})
    return settlement, True


def settlement_payload(settlement, *, staff=True):
    from app.services.finance_payloads import amount

    out = {
        "id": settlement.id, "kind": settlement.kind, "partyType": settlement.party_type,
        "partyId": settlement.party_id, "currency": settlement.currency,
        "amount": amount(settlement.amount_minor, settlement.currency),
        "externalReference": settlement.external_reference, "paidOn": settlement.paid_on.isoformat(),
        "paymentMethod": settlement.payment_method, "recordCount": len(settlement.items or []),
        "recordedAt": settlement.created_at.isoformat() if settlement.created_at else None,
    }
    if staff:
        out.update({"note": settlement.note, "items": settlement.items or [],
                    "recordedBy": settlement.recorded_by.full_name if settlement.recorded_by else None})
    return out
