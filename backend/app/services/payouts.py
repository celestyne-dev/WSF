"""Batch D1c: manual payout workflow (no money is ever moved by WSF).

  propose  (finance.manage)  amount <= eligible balance, >= agreement minimum
  approve  (finance.approve) re-checks the balance under the party lock and
                             RESERVES the amount (ledger payout_reserved)
  complete (finance.manage)  needs the external payment reference, the date
                             paid and an explicit confirmation; posts
                             payout_completed (balance and reservation -X)
  reject   proposed -> rejected (nothing was reserved)
  cancel / fail   approved -> cancelled/failed; reservation released
  reconcile       completed -> reconciliation note recorded

Concurrency: every step locks the party row, and a partial unique index
allows one open payout per party and currency, so two requests can never
reserve the same earnings. A completed payout is never edited: an error is
corrected with a manual adjustment (ledger) and a new payout.
"""
import datetime as dt

from flask import current_app
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.finance import PAYOUT_OPEN, Payout
from app.models.partners import PartnerAgreement, PartnerProfile
from app.services.audit import log_action
from app.services.commerce_activation import is_enabled
from app.services.ledger import partner_balances, post_entry
from app.utils.responses import ApiError


def _now():
    return dt.datetime.now(dt.timezone.utc)


def _err(message, status=409, code="invalid_transition", **details):
    raise ApiError(message, status, code=code, errors=details or None)


def _lock_partner(partner_id):
    partner = PartnerProfile.query.with_for_update().populate_existing().filter_by(id=partner_id).one_or_none()
    if partner is None:
        _err("Partner not found.", 404, "not_found")
    return partner


def _lock_payout(payout_id):
    payout = Payout.query.filter_by(id=payout_id).one_or_none()
    if payout is None:
        _err("Payout not found.", 404, "not_found")
    if payout.party_type == "partner":
        _lock_partner(payout.party_id)
    else:
        from app.services.affiliates import lock_affiliate

        lock_affiliate(payout.party_id)
    return Payout.query.with_for_update().populate_existing().filter_by(id=payout_id).one()


def minimum_payout(partner, currency):
    """The minimum from the partner's latest active (or most recent)
    agreement; None = no minimum agreed (owner decision O18)."""
    agreements = PartnerAgreement.query.filter(PartnerAgreement.partner_id == partner.id,
                                               PartnerAgreement.status.in_(("active", "suspended", "terminated",
                                                                            "superseded"))) \
        .order_by(PartnerAgreement.activated_at.desc().nullslast(), PartnerAgreement.id.desc()).all()
    for agreement in sorted(agreements, key=lambda a: a.status != "active"):
        value = (agreement.minimum_payout or {}).get(currency)
        if value is not None:
            return int(value)
    return None


def _balances(party_type, party_id, currency):
    if party_type == "partner":
        return partner_balances(party_id, currency)
    from app.services.affiliates import affiliate_balances

    return affiliate_balances(party_id, currency)


def _require_separate(payout, actor, what):
    if current_app.config.get("FINANCE_REQUIRE_SEPARATE_APPROVER") and payout.proposed_by_id == actor.id:
        _err(f"Another approver must {what} a payout you proposed.", 403, "separate_approver_required")


def propose_payout(party_type, party_id, currency, amount_minor, actor, note=None, period_label=None):
    from app.services.partners import SUPPORTED_CURRENCIES

    if currency not in SUPPORTED_CURRENCIES:
        _err("Choose KES or USD.", 422, "validation_error")
    if party_type == "partner":
        if not is_enabled("partnerPayouts"):
            _err("Partner payouts are switched off (Commerce activation).", 409, "feature_disabled")
        party = _lock_partner(party_id)
        if not party.payout_eligible:
            _err("This partner isn't marked payout-eligible.", 409, "not_payout_eligible")
        minimum = minimum_payout(party, currency)
    else:
        from app.services.affiliates import affiliate_payout_rules

        party, minimum = affiliate_payout_rules(party_id, currency)
    balances = _balances(party_type, party_id, currency)
    eligible = balances["eligibleMinor"]
    if amount_minor is None:
        amount_minor = eligible
    if isinstance(amount_minor, bool) or not isinstance(amount_minor, int) or amount_minor <= 0:
        _err("There is nothing payable yet." if eligible <= 0 else "amountMinor must be a whole number above zero.",
             422, "validation_error", eligibleMinor=eligible)
    if amount_minor > eligible:
        _err("That is more than the eligible balance.", 422, "exceeds_eligible", eligibleMinor=eligible)
    if minimum is not None and amount_minor < minimum:
        _err("That is below the agreed minimum payout.", 422, "below_minimum", minimumMinor=minimum)
    payout = Payout(party_type=party_type, party_id=party_id, currency=currency, amount_minor=amount_minor,
                    status="proposed", proposed_by_id=actor.id, eligible_at_proposal_minor=eligible,
                    note=(note or "").strip()[:1000] or None, period_label=(period_label or "").strip()[:20] or None)
    db.session.add(payout)
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        _err("There is already an open payout for this party and currency.", 409, "payout_already_open")
    db.session.commit()
    log_action(actor, "payout.proposed", "Payout", payout.id,
               changes={"party": f"{party_type}:{party_id}", "currency": currency, "amountMinor": amount_minor})
    return payout


def approve_payout(payout_id, actor):
    if not actor.has_permission("finance.approve"):
        _err("Only a financial approver can approve payouts.", 403, "forbidden")
    payout = _lock_payout(payout_id)
    if payout.status != "proposed":
        db.session.rollback()
        _err(f"A {payout.status} payout can't be approved.")
    _require_separate(payout, actor, "approve")
    eligible = _balances(payout.party_type, payout.party_id, payout.currency)["eligibleMinor"]
    if payout.amount_minor > eligible:
        db.session.rollback()
        _err("The eligible balance has fallen below this payout (e.g. a refund since it was proposed). "
             "Reject it and propose again.", 409, "exceeds_eligible", eligibleMinor=eligible)
    payout.status = "approved"
    payout.approved_by_id = actor.id
    payout.approved_at = _now()
    post_entry(party_type=payout.party_type, party_id=payout.party_id, currency=payout.currency,
               entry_type="payout_reserved", reserved_minor=payout.amount_minor,
               idempotency_key=f"payout:{payout.id}:reserve", payout_id=payout.id, actor=actor,
               source_reference=f"payout-{payout.id}")
    db.session.commit()
    log_action(actor, "payout.approved", "Payout", payout.id,
               changes={"amountMinor": payout.amount_minor, "selfApproved": payout.proposed_by_id == actor.id})
    return payout


def complete_payout(payout_id, actor, *, external_reference, paid_on, payment_method=None, confirmed=False):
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
    payout = _lock_payout(payout_id)
    if payout.status == "completed" and payout.external_reference == ref:
        db.session.commit()
        return payout  # replay of the same completion
    if payout.status != "approved":
        db.session.rollback()
        _err(f"A {payout.status} payout can't be completed.")
    payout.status = "completed"
    payout.external_reference = ref
    payout.paid_on = paid_date
    payout.payment_method = (payment_method or "").strip()[:60] or None
    payout.completed_by_id = actor.id
    payout.completed_at = _now()
    try:
        db.session.flush()
    except IntegrityError:
        db.session.rollback()
        _err("This payment reference is already recorded on another payout.", 409, "duplicate_reference")
    post_entry(party_type=payout.party_type, party_id=payout.party_id, currency=payout.currency,
               entry_type="payout_completed", amount_minor=-payout.amount_minor,
               reserved_minor=-payout.amount_minor, idempotency_key=f"payout:{payout.id}:complete",
               payout_id=payout.id, actor=actor, source_reference=ref)
    db.session.commit()
    log_action(actor, "payout.completed", "Payout", payout.id, changes={"reference": ref, "paidOn": str(paid_date)})
    return payout


def close_payout(payout_id, action, reason, actor):
    """reject (proposed), cancel or fail (approved)."""
    allowed = {"reject": ("proposed", "rejected"), "cancel": ("approved", "cancelled"),
               "fail": ("approved", "failed")}
    if action not in allowed:
        _err("Unknown action.", 404, "not_found")
    if not (reason or "").strip():
        _err("Give a reason.", 422, "validation_error")
    payout = _lock_payout(payout_id)
    source, target = allowed[action]
    if payout.status != source:
        db.session.rollback()
        _err(f"A {payout.status} payout can't be {target}.")
    payout.status = target
    payout.closed_reason = reason.strip()[:500]
    if source == "approved":
        post_entry(party_type=payout.party_type, party_id=payout.party_id, currency=payout.currency,
                   entry_type="payout_released", reserved_minor=-payout.amount_minor,
                   idempotency_key=f"payout:{payout.id}:release", payout_id=payout.id, actor=actor,
                   memo=payout.closed_reason)
    db.session.commit()
    log_action(actor, f"payout.{target}", "Payout", payout.id, changes={"reason": payout.closed_reason})
    return payout


def reconcile_payout(payout_id, note, actor):
    payout = _lock_payout(payout_id)
    if payout.status != "completed":
        db.session.rollback()
        _err("Only a completed payout can be reconciled.")
    if payout.reconciled_at is not None:
        db.session.commit()
        return payout
    if not (note or "").strip():
        _err("Describe how the payment was matched (e.g. bank statement line).", 422, "validation_error")
    payout.reconciled_at = _now()
    payout.reconciled_by_id = actor.id
    payout.reconciliation_note = note.strip()[:1000]
    db.session.commit()
    log_action(actor, "payout.reconciled", "Payout", payout.id)
    return payout


def payout_payload(payout):
    from app.services.finance_payloads import amount

    def who(user):
        return user.full_name if user else None

    def iso(v):
        return v.isoformat() if v else None

    return {
        "id": payout.id, "partyType": payout.party_type, "partyId": payout.party_id, "currency": payout.currency,
        "amount": amount(payout.amount_minor, payout.currency), "status": payout.status,
        "open": payout.status in PAYOUT_OPEN, "periodLabel": payout.period_label, "note": payout.note,
        "eligibleAtProposal": amount(payout.eligible_at_proposal_minor, payout.currency),
        "proposedBy": who(payout.proposed_by), "proposedAt": iso(payout.proposed_at),
        "approvedBy": who(payout.approved_by), "approvedAt": iso(payout.approved_at),
        "completedBy": who(payout.completed_by), "completedAt": iso(payout.completed_at),
        "closedReason": payout.closed_reason, "paymentMethod": payout.payment_method,
        "externalReference": payout.external_reference, "paidOn": iso(payout.paid_on),
        "reconciledAt": iso(payout.reconciled_at), "reconciledBy": who(payout.reconciled_by),
        "reconciliationNote": payout.reconciliation_note,
    }
