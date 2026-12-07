"""Batch D1a: commercial learning partners, membership and versioned
agreements. All validation is explicit allowlist parsing (no mass
assignment): unknown fields are refused, ids from the payload never
choose which partner or agreement is changed (the URL does).

Agreement lifecycle:
    draft --approve--> approved --activate--> active <--> suspended
    active/suspended/approved --terminate--> terminated
    active --(activating a newer version of the same reference)--> superseded
"Expired" is not stored: an active agreement whose effective_to has passed
reads as expired and covers no new sale (effective_status()).
"""
import datetime as dt
import re


from app.extensions import db
from app.models.learning import LearningProgram
from app.models.partners import (
    AFFILIATE_BEARERS,
    AGREEMENT_DEDUCTIONS,
    BPS_TOTAL,
    LIABILITY_RULES,
    PARTNER_MEMBER_ROLES,
    PARTNER_STATUS_TRANSITIONS,
    PARTNERSHIP_MODELS,
    PartnerAgreement,
    PartnerMember,
    PartnerProfile,
)
from app.models.people import Organization
from app.services.audit import log_action
from app.services.money import MoneyError, format_money, from_minor_units, to_minor_units
from app.utils.responses import ApiError

SUPPORTED_CURRENCIES = ("KES", "USD")  # no new currency without owner approval
REVENUE_MODELS = ("hosted", "co_created")  # models that sell through WSF checkout


def _err(message, field=None, status=422, code="validation_error"):
    raise ApiError(message, status, code=code, errors={field: [message]} if field else None)


def _today():
    return dt.datetime.now(dt.timezone.utc).date()


def _text(data, key, limit, field=None):
    value = data.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        _err(f"{key} must be text.", field or key)
    value = value.strip()
    if len(value) > limit:
        _err(f"{key} is longer than {limit} characters.", field or key)
    return value or None


def _date(data, key):
    value = data.get(key)
    if value in (None, ""):
        return None
    try:
        return dt.date.fromisoformat(str(value))
    except ValueError:
        _err(f"{key} must be a date (YYYY-MM-DD).", key)


def _bool(data, key):
    value = data.get(key)
    if not isinstance(value, bool):
        _err(f"{key} must be true or false.", key)
    return value


def _currencies(value, key="currencies"):
    if not isinstance(value, list) or not all(isinstance(c, str) for c in value):
        _err("currencies must be a list of currency codes.", key)
    codes = []
    for c in value:
        code = c.strip().upper()
        if code not in SUPPORTED_CURRENCIES:
            _err(f"{code} is not supported. Batch D keeps KES and USD only.", key)
        if code not in codes:
            codes.append(code)
    return codes


def _email(data, key):
    value = _text(data, key, 255)
    if value and ("@" not in value or " " in value):
        _err(f"{key} must be an email address.", key)
    return value


def _url(data, key):
    value = _text(data, key, 500)
    # A site path must not be protocol-relative ("//host" or "/\\host").
    if value and not (value.startswith("https://")
                      or (value.startswith("/") and not value.startswith(("//", "/\\")))):
        _err(f"{key} must be an https:// link or a site path starting with /.", key)
    return value


def _reject_unknown(data, allowed):
    unknown = sorted(set(data) - set(allowed))
    if unknown:
        _err(f"Unknown field(s): {', '.join(unknown)}.")


# --- partners -------------------------------------------------------------------------------------

PARTNER_FIELDS = (
    "organizationId", "partnershipInquiryId", "partnershipModel", "primaryContactName", "primaryContactEmail",
    "primaryContactPhone", "businessEmail", "businessPhone", "businessAddress", "internalNotes", "effectiveFrom",
    "effectiveTo", "currencies", "financiallyEligible", "payoutEligible",
)


def _apply_partner_fields(partner, data, creating):
    _reject_unknown(data, PARTNER_FIELDS)
    if creating:
        org_id = data.get("organizationId")
        if not isinstance(org_id, int):
            _err("Choose an organization.", "organizationId")
        org = db.session.get(Organization, org_id)
        if org is None:
            _err("Organization not found.", "organizationId", 404, "not_found")
        if PartnerProfile.query.filter_by(organization_id=org.id).first() is not None:
            _err("This organization already has a partner record.", "organizationId", 409, "conflict")
        partner.organization = org
    elif "organizationId" in data and data["organizationId"] != partner.organization_id:
        _err("A partner record cannot be moved to another organization.", "organizationId")

    if creating or "partnershipModel" in data:
        model = data.get("partnershipModel")
        if model not in PARTNERSHIP_MODELS:
            _err(f"partnershipModel must be one of {', '.join(PARTNERSHIP_MODELS)}.", "partnershipModel")
        partner.partnership_model = model
    if "partnershipInquiryId" in data:
        inquiry_id = data["partnershipInquiryId"]
        if inquiry_id is not None:
            from app.models.commerce import PartnershipInquiry

            if not isinstance(inquiry_id, int) or db.session.get(PartnershipInquiry, inquiry_id) is None:
                _err("Partnership inquiry not found.", "partnershipInquiryId", 404, "not_found")
        partner.partnership_inquiry_id = inquiry_id
    for key, attr, limit in (("primaryContactName", "primary_contact_name", 200),
                             ("primaryContactPhone", "primary_contact_phone", 50),
                             ("businessPhone", "business_phone", 50),
                             ("businessAddress", "business_address", 1000),
                             ("internalNotes", "internal_notes", 10000)):
        if key in data:
            setattr(partner, attr, _text(data, key, limit))
    for key, attr in (("primaryContactEmail", "primary_contact_email"), ("businessEmail", "business_email")):
        if key in data:
            setattr(partner, attr, _email(data, key))
    if "effectiveFrom" in data:
        partner.effective_from = _date(data, "effectiveFrom")
    if "effectiveTo" in data:
        partner.effective_to = _date(data, "effectiveTo")
    if partner.effective_from and partner.effective_to and partner.effective_to < partner.effective_from:
        _err("effectiveTo is before effectiveFrom.", "effectiveTo")
    if "currencies" in data:
        partner.currencies = _currencies(data["currencies"])
    elif creating:
        partner.currencies = []
    for key, attr in (("financiallyEligible", "financially_eligible"), ("payoutEligible", "payout_eligible")):
        if key in data:
            setattr(partner, attr, _bool(data, key))


def create_partner(data, actor):
    partner = PartnerProfile(status="inquiry", created_by_id=actor.id, updated_by_id=actor.id)
    _apply_partner_fields(partner, data, creating=True)
    db.session.add(partner)
    db.session.commit()
    log_action(actor, "partner.created", "PartnerProfile", partner.id,
               changes={"organizationId": partner.organization_id, "model": partner.partnership_model})
    return partner


def update_partner(partner, data, actor):
    _apply_partner_fields(partner, data, creating=False)
    partner.updated_by_id = actor.id
    db.session.commit()
    log_action(actor, "partner.updated", "PartnerProfile", partner.id, changes={"fields": sorted(data)})
    return partner


def change_partner_status(partner, status, reason, actor):
    locked = PartnerProfile.query.with_for_update().populate_existing().filter_by(id=partner.id).one()
    allowed = PARTNER_STATUS_TRANSITIONS.get(locked.status, ())
    if status not in allowed:
        _err(f"A {locked.status} partner can't move to {status}." if status else "Choose a status.", "status",
             409 if status else 422, "invalid_transition" if status else "validation_error")
    if status in ("suspended", "terminated", "archived") and not (reason or "").strip():
        _err("Give a reason for this change.", "reason")
    previous = locked.status
    locked.status = status
    locked.status_reason = (reason or "").strip()[:500] or None
    locked.status_changed_at = dt.datetime.now(dt.timezone.utc)
    locked.updated_by_id = actor.id
    ended = []
    if status == "terminated":
        # Ends every agreement that could still start a sale. Recorded sales,
        # amounts owed and learners' access are untouched.
        for agreement in locked.agreements:
            if agreement.status in ("approved", "active", "suspended"):
                agreement.status = "terminated"
                agreement.ended_at = locked.status_changed_at
                agreement.status_reason = "Partner terminated."
                ended.append(agreement.id)
    db.session.commit()
    log_action(actor, "partner.status_changed", "PartnerProfile", locked.id,
               changes={"from": previous, "to": status, "reason": locked.status_reason, "agreementsEnded": ended})
    return locked


def partner_is_trading(partner):
    """Partner status that may start new sales or payouts."""
    return partner is not None and partner.status == "active"


def partner_for_organization(organization_id):
    if organization_id is None:
        return None
    return PartnerProfile.query.filter_by(organization_id=organization_id).first()


def add_member(partner, data, actor):
    from app.models.user import User

    _reject_unknown(data, ("email", "role"))
    role = data.get("role")
    if role not in PARTNER_MEMBER_ROLES:
        _err(f"role must be one of {', '.join(PARTNER_MEMBER_ROLES)}.", "role")
    email = (data.get("email") or "").strip().lower() if isinstance(data.get("email"), str) else ""
    user = User.query.filter(db.func.lower(User.email) == email).first() if email else None
    if user is None:
        _err("No account uses that email. The person must create a WSF account first.", "email", 404, "not_found")
    if PartnerMember.query.filter_by(partner_id=partner.id, user_id=user.id).first() is not None:
        _err("This person is already a member of this partner.", "email", 409, "conflict")
    member = PartnerMember(partner_id=partner.id, user_id=user.id, role=role, added_by_id=actor.id)
    db.session.add(member)
    db.session.commit()
    log_action(actor, "partner.member_added", "PartnerProfile", partner.id,
               changes={"userId": user.id, "role": role})
    return member


def update_member_role(member, role, actor):
    if role not in PARTNER_MEMBER_ROLES:
        _err(f"role must be one of {', '.join(PARTNER_MEMBER_ROLES)}.", "role")
    previous = member.role
    member.role = role
    db.session.commit()
    log_action(actor, "partner.member_role_changed", "PartnerProfile", member.partner_id,
               changes={"userId": member.user_id, "from": previous, "to": role})
    return member


def remove_member(member, actor):
    partner_id, user_id = member.partner_id, member.user_id
    db.session.delete(member)
    db.session.commit()
    log_action(actor, "partner.member_removed", "PartnerProfile", partner_id, changes={"userId": user_id})


# --- agreements -----------------------------------------------------------------------------------

AGREEMENT_FIELDS = (
    "reference", "partnershipModel", "effectiveFrom", "effectiveTo", "currencies", "programIds", "partnerShareBps",
    "deductions", "refundResponsibility", "chargebackResponsibility", "affiliateCommissionBearer", "payoutTerms",
    "minimumPayout", "holdingDays", "certificateEligible", "circleEligible", "lifetimeEligible",
    "affiliateEligible", "bundleEligible", "sponsorshipTerms", "purchasingArrangement", "supportContact",
    "refundTermsUrl", "certificateIssuer", "internalNotes", "settlementMethod", "paystackSubaccountCode",
)


def _choice(data, key, choices):
    value = data.get(key)
    if value is not None and value not in choices:
        _err(f"{key} must be one of {', '.join(choices)}.", key)
    return value


def _minimum_payout(value):
    if not isinstance(value, dict):
        _err("minimumPayout must map a currency to an amount, e.g. {\"KES\": \"5000.00\"}.", "minimumPayout")
    out = {}
    for code, amount in value.items():
        cur = _currencies([code], "minimumPayout")[0]
        if amount in (None, ""):
            continue
        try:
            out[cur] = to_minor_units(amount if not isinstance(amount, (int,)) else str(amount), cur)
        except MoneyError as exc:
            _err(f"minimumPayout {cur}: {exc}", "minimumPayout")
    return out


def _apply_agreement_fields(agreement, data, partner):
    _reject_unknown(data, AGREEMENT_FIELDS)
    if "reference" in data or agreement.reference is None:
        ref = _text(data, "reference", 60)
        if not ref:
            _err("Give the agreement a reference (e.g. the contract number).", "reference")
        agreement.reference = ref
    if "partnershipModel" in data or agreement.partnership_model is None:
        model = data.get("partnershipModel", partner.partnership_model)
        if model not in PARTNERSHIP_MODELS:
            _err(f"partnershipModel must be one of {', '.join(PARTNERSHIP_MODELS)}.", "partnershipModel")
        agreement.partnership_model = model
    if "effectiveFrom" in data:
        agreement.effective_from = _date(data, "effectiveFrom")
    if "effectiveTo" in data:
        agreement.effective_to = _date(data, "effectiveTo")
    if agreement.effective_from and agreement.effective_to and agreement.effective_to < agreement.effective_from:
        _err("effectiveTo is before effectiveFrom.", "effectiveTo")
    if "currencies" in data:
        agreement.currencies = _currencies(data["currencies"])
    if "partnerShareBps" in data:
        bps = data["partnerShareBps"]
        if bps is None:
            agreement.partner_share_bps = agreement.wsf_share_bps = None
        elif isinstance(bps, bool) or not isinstance(bps, int) or not 0 <= bps <= BPS_TOTAL:
            _err("partnerShareBps must be a whole number of basis points from 0 to 10000 (10000 = 100 %).",
                 "partnerShareBps")
        else:
            agreement.partner_share_bps = bps
            agreement.wsf_share_bps = BPS_TOTAL - bps
    if "deductions" in data:
        value = data["deductions"]
        if not isinstance(value, list) or any(d not in AGREEMENT_DEDUCTIONS for d in value):
            _err(f"deductions may only list {', '.join(AGREEMENT_DEDUCTIONS)}.", "deductions")
        agreement.deductions = sorted(set(value))
    if "refundResponsibility" in data:
        agreement.refund_responsibility = _choice(data, "refundResponsibility", LIABILITY_RULES)
    if "chargebackResponsibility" in data:
        agreement.chargeback_responsibility = _choice(data, "chargebackResponsibility", LIABILITY_RULES)
    if "affiliateCommissionBearer" in data:
        agreement.affiliate_commission_bearer = _choice(data, "affiliateCommissionBearer", AFFILIATE_BEARERS)
    if "minimumPayout" in data:
        agreement.minimum_payout = _minimum_payout(data["minimumPayout"])
    if "holdingDays" in data:
        days = data["holdingDays"]
        if days is not None and (isinstance(days, bool) or not isinstance(days, int) or not 0 <= days <= 365):
            _err("holdingDays must be a whole number from 0 to 365.", "holdingDays")
        agreement.holding_days = days
    for key, attr in (("certificateEligible", "certificate_eligible"), ("circleEligible", "circle_eligible"),
                      ("lifetimeEligible", "lifetime_eligible"), ("affiliateEligible", "affiliate_eligible"),
                      ("bundleEligible", "bundle_eligible")):
        if key in data:
            setattr(agreement, attr, _bool(data, key))
    for key, attr, limit in (("payoutTerms", "payout_terms", 5000), ("sponsorshipTerms", "sponsorship_terms", 5000),
                             ("purchasingArrangement", "purchasing_arrangement", 2000),
                             ("supportContact", "support_contact", 300),
                             ("certificateIssuer", "certificate_issuer", 200),
                             ("internalNotes", "internal_notes", 10000)):
        if key in data:
            setattr(agreement, attr, _text(data, key, limit))
    if "refundTermsUrl" in data:
        agreement.refund_terms_url = _url(data, "refundTermsUrl")
    if "settlementMethod" in data:
        method = data["settlementMethod"]
        if method == "paystack_split":
            # Not confirmed for WSF's Paystack account (owner decision):
            # sales are settled manually until it is.
            _err("Paystack split settlement isn't available yet; use manual settlement.", "settlementMethod")
        if method != "manual":
            _err("settlementMethod must be manual.", "settlementMethod")
        agreement.settlement_method = method
    if "paystackSubaccountCode" in data:
        code = _text(data, "paystackSubaccountCode", 60)
        if code and not re.fullmatch(r"ACCT_[A-Za-z0-9]{1,55}", code):
            _err("Enter the subaccount code exactly as the Paystack Dashboard shows it (ACCT_…).",
                 "paystackSubaccountCode")
        agreement.paystack_subaccount_code = code
    if "programIds" in data:
        ids = data["programIds"]
        if not isinstance(ids, list) or not all(isinstance(i, int) and not isinstance(i, bool) for i in ids):
            _err("programIds must be a list of program ids.", "programIds")
        programs = LearningProgram.query.filter(LearningProgram.id.in_(ids)).all() if ids else []
        if len(programs) != len(set(ids)):
            _err("One or more programs were not found.", "programIds", 404, "not_found")
        foreign = [p.title for p in programs if p.provider_organization_id != partner.organization_id]
        if foreign:
            _err("These programs aren't provided by this partner: " + ", ".join(foreign)
                 + ". Set the partner as the program's provider first.", "programIds")
        agreement.programs = programs


def _require_draft(agreement):
    if agreement.status != "draft":
        _err("Approved agreement terms can't be edited. Create a new version instead.", None, 409,
             "agreement_locked")


def create_agreement(partner, data, actor):
    agreement = PartnerAgreement(partner=partner, version=1, status="draft", created_by_id=actor.id,
                                 currencies=[], deductions=[], minimum_payout={})
    _apply_agreement_fields(agreement, data, partner)
    if PartnerAgreement.query.filter_by(partner_id=partner.id, reference=agreement.reference).first() is not None:
        _err("This reference is already used. Create a new version of that agreement instead.", "reference", 409,
             "conflict")
    db.session.add(agreement)
    db.session.commit()
    log_action(actor, "partner_agreement.created", "PartnerAgreement", agreement.id,
               changes={"partnerId": partner.id, "reference": agreement.reference, "version": 1})
    return agreement


def update_agreement(agreement, data, actor):
    _require_draft(agreement)
    old_reference = agreement.reference
    _apply_agreement_fields(agreement, data, agreement.partner)
    if agreement.reference != old_reference:
        if agreement.version != 1:
            _err("A new version keeps its agreement's reference.", "reference")
        clash = PartnerAgreement.query.filter(PartnerAgreement.partner_id == agreement.partner_id,
                                              PartnerAgreement.reference == agreement.reference,
                                              PartnerAgreement.id != agreement.id).first()
        if clash is not None:
            _err("This reference is already used.", "reference", 409, "conflict")
    db.session.commit()
    log_action(actor, "partner_agreement.updated", "PartnerAgreement", agreement.id, changes={"fields": sorted(data)})
    return agreement


def delete_draft_agreement(agreement, actor):
    _require_draft(agreement)
    agreement_id = agreement.id
    db.session.delete(agreement)
    db.session.commit()
    log_action(actor, "partner_agreement.draft_deleted", "PartnerAgreement", agreement_id)


def agreement_problems(agreement):
    """What still stops this agreement from being approved. Empty list =
    complete. Nothing here supplies a value: each gap must be filled in."""
    problems = []
    if not agreement.effective_from:
        problems.append("Set the date the agreement takes effect.")
    if not agreement.currencies:
        problems.append("Choose at least one currency.")
    if agreement.partnership_model in REVENUE_MODELS:
        if agreement.partner_share_bps is None:
            problems.append("Enter the approved revenue share (no default exists).")
        if not agreement.refund_responsibility:
            problems.append("State who bears refunds.")
        if not agreement.chargeback_responsibility:
            problems.append("State who bears chargebacks.")
        if not agreement.programs:
            problems.append("Attach the programs this agreement covers.")
    if agreement.certificate_eligible and not agreement.certificate_issuer:
        problems.append("Name the certificate issuer, or leave certificates off.")
    if agreement.affiliate_eligible and not agreement.affiliate_commission_bearer:
        problems.append("State who bears affiliate commission.")
    if agreement.circle_eligible or agreement.lifetime_eligible:
        problems.append("Circle or Lifetime inclusion needs an approved membership compensation model (O22); "
                        "none exists yet, so leave these off.")
    return problems


def _require_finance_approver(agreement, actor, action):
    """Approving, activating and changing commercial terms is a finance
    decision (finance.manage). One approval step: no second approver."""
    if not actor.has_permission("finance.manage"):
        _err("Only a finance manager can do this.", None, 403, "forbidden")


def approve_agreement(agreement, actor):
    _require_draft(agreement)
    _require_finance_approver(agreement, actor, "approve")
    problems = agreement_problems(agreement)
    if problems:
        raise ApiError("This agreement isn't complete yet.", 422, code="agreement_incomplete",
                       errors={"problems": problems})
    agreement.status = "approved"
    agreement.approved_by_id = actor.id
    agreement.approved_at = dt.datetime.now(dt.timezone.utc)
    db.session.commit()
    log_action(actor, "partner_agreement.approved", "PartnerAgreement", agreement.id,
               changes={"terms": terms_snapshot(agreement), "selfApproved": agreement.created_by_id == actor.id})
    return agreement


def activate_agreement(agreement, actor):
    _require_finance_approver(agreement, actor, "activate")
    partner = PartnerProfile.query.with_for_update().populate_existing().filter_by(id=agreement.partner_id).one()
    if agreement.status != "approved":
        _err("Only an approved agreement can be activated.", None, 409, "invalid_transition")
    if not partner_is_trading(partner):
        _err("The partner must be active before an agreement can be activated.", None, 409, "partner_not_active")
    if agreement.effective_to and agreement.effective_to < _today():
        _err("This agreement's end date has passed.", None, 409, "agreement_expired")
    previous = PartnerAgreement.query.filter(PartnerAgreement.partner_id == partner.id,
                                             PartnerAgreement.reference == agreement.reference,
                                             PartnerAgreement.status.in_(("active", "suspended")),
                                             PartnerAgreement.id != agreement.id).all()
    covered_elsewhere = []
    program_ids = {p.id for p in agreement.programs}
    for other in PartnerAgreement.query.filter(PartnerAgreement.partner_id == partner.id,
                                               PartnerAgreement.status.in_(("active", "suspended")),
                                               PartnerAgreement.reference != agreement.reference).all():
        overlap = program_ids & {p.id for p in other.programs}
        if overlap:
            covered_elsewhere.append(other.reference)
    if covered_elsewhere:
        _err("Some programs are already covered by another active agreement (" + ", ".join(covered_elsewhere)
             + "). End that agreement first.", None, 409, "program_already_covered")
    now = dt.datetime.now(dt.timezone.utc)
    for old in previous:
        old.status = "superseded"
        old.ended_at = now
        old.status_reason = f"Superseded by version {agreement.version}."
    db.session.flush()
    agreement.status = "active"
    agreement.activated_by_id = actor.id
    agreement.activated_at = now
    db.session.commit()
    log_action(actor, "partner_agreement.activated", "PartnerAgreement", agreement.id,
               changes={"superseded": [o.id for o in previous], "selfApproved": agreement.created_by_id == actor.id})
    return agreement


def set_agreement_status(agreement, status, reason, actor):
    """suspend / resume / terminate."""
    _require_finance_approver(agreement, actor, "change")
    transitions = {"suspended": ("active",), "active": ("suspended",),
                   "terminated": ("approved", "active", "suspended")}
    if status not in transitions or agreement.status not in transitions[status]:
        _err(f"A {agreement.status} agreement can't become {status}.", None, 409, "invalid_transition")
    if status in ("suspended", "terminated") and not (reason or "").strip():
        _err("Give a reason for this change.", "reason")
    if status == "active" and not partner_is_trading(agreement.partner):
        _err("The partner must be active first.", None, 409, "partner_not_active")
    previous = agreement.status
    agreement.status = status
    agreement.status_reason = (reason or "").strip()[:500] or None
    if status == "terminated":
        agreement.ended_at = dt.datetime.now(dt.timezone.utc)
    db.session.commit()
    log_action(actor, f"partner_agreement.{status}", "PartnerAgreement", agreement.id,
               changes={"from": previous, "reason": agreement.status_reason})
    return agreement


def new_agreement_version(agreement, actor):
    """Copies an agreement into a new draft version (same reference). The
    original keeps its status and terms until the new version is
    activated."""
    if agreement.status == "draft":
        _err("This version is still a draft; edit it directly.", None, 409, "invalid_transition")
    if PartnerAgreement.query.filter_by(partner_id=agreement.partner_id, reference=agreement.reference,
                                        status="draft").first() is not None:
        _err("A draft version of this agreement already exists.", None, 409, "conflict")
    latest = db.session.query(db.func.max(PartnerAgreement.version)).filter_by(
        partner_id=agreement.partner_id, reference=agreement.reference).scalar()
    copy = PartnerAgreement(partner_id=agreement.partner_id, reference=agreement.reference, version=latest + 1,
                            supersedes_id=agreement.id, status="draft", created_by_id=actor.id)
    for column in ("partnership_model", "effective_from", "effective_to", "partner_share_bps", "wsf_share_bps",
                   "refund_responsibility", "chargeback_responsibility", "affiliate_commission_bearer",
                   "payout_terms", "holding_days", "certificate_eligible", "circle_eligible", "lifetime_eligible",
                   "affiliate_eligible", "bundle_eligible", "sponsorship_terms", "purchasing_arrangement",
                   "support_contact", "refund_terms_url", "certificate_issuer", "settlement_method",
                   "paystack_subaccount_code"):
        setattr(copy, column, getattr(agreement, column))
    copy.currencies = list(agreement.currencies or [])
    copy.deductions = list(agreement.deductions or [])
    copy.minimum_payout = dict(agreement.minimum_payout or {})
    copy.programs = list(agreement.programs)
    db.session.add(copy)
    db.session.commit()
    log_action(actor, "partner_agreement.version_created", "PartnerAgreement", copy.id,
               changes={"from": agreement.id, "version": copy.version})
    return copy


def effective_status(agreement, on=None):
    on = on or _today()
    if agreement.status == "active":
        if agreement.effective_to and agreement.effective_to < on:
            return "expired"
        if agreement.effective_from and agreement.effective_from > on:
            return "scheduled"
    return agreement.status


def covering_agreement(program, on=None):
    """The active, in-date agreement covering `program`, or None."""
    partner = partner_for_organization(program.provider_organization_id)
    if partner is None:
        return None
    for agreement in PartnerAgreement.query.filter_by(partner_id=partner.id, status="active").all():
        if effective_status(agreement, on) == "active" and program in agreement.programs:
            return agreement
    return None


def terms_snapshot(agreement):
    """The immutable financial terms a sale is calculated with."""
    return {
        "agreementId": agreement.id, "reference": agreement.reference, "version": agreement.version,
        "partnerId": agreement.partner_id, "partnershipModel": agreement.partnership_model,
        "partnerShareBps": agreement.partner_share_bps, "wsfShareBps": agreement.wsf_share_bps,
        "deductions": list(agreement.deductions or []),
        "refundResponsibility": agreement.refund_responsibility,
        "chargebackResponsibility": agreement.chargeback_responsibility,
        "affiliateCommissionBearer": agreement.affiliate_commission_bearer,
        "holdingDays": agreement.holding_days, "minimumPayout": dict(agreement.minimum_payout or {}),
        "currencies": list(agreement.currencies or []),
        "settlementMethod": agreement.settlement_method or "manual",
        "paystackSubaccountCode": agreement.paystack_subaccount_code,
    }


# --- payloads -------------------------------------------------------------------------------------

def _iso(value):
    return value.isoformat() if value else None


def _money_map(values):
    return {cur: {"amountMinor": amount, "amount": str(from_minor_units(amount, cur)),
                  "formatted": format_money(amount, cur)} for cur, amount in (values or {}).items()}


def agreement_payload(agreement):
    return {
        "id": agreement.id, "partnerId": agreement.partner_id, "reference": agreement.reference,
        "version": agreement.version, "supersedesId": agreement.supersedes_id, "status": agreement.status,
        "effectiveStatus": effective_status(agreement), "partnershipModel": agreement.partnership_model,
        "effectiveFrom": _iso(agreement.effective_from), "effectiveTo": _iso(agreement.effective_to),
        "currencies": list(agreement.currencies or []),
        "programs": [{"id": p.id, "title": p.title, "slug": p.slug, "status": p.status} for p in agreement.programs],
        "partnerShareBps": agreement.partner_share_bps, "wsfShareBps": agreement.wsf_share_bps,
        "deductions": list(agreement.deductions or []),
        "refundResponsibility": agreement.refund_responsibility,
        "chargebackResponsibility": agreement.chargeback_responsibility,
        "affiliateCommissionBearer": agreement.affiliate_commission_bearer,
        "payoutTerms": agreement.payout_terms, "minimumPayout": _money_map(agreement.minimum_payout),
        "holdingDays": agreement.holding_days, "certificateEligible": agreement.certificate_eligible,
        "settlementMethod": agreement.settlement_method or "manual",
        "paystackSubaccountCode": agreement.paystack_subaccount_code,
        "circleEligible": agreement.circle_eligible, "lifetimeEligible": agreement.lifetime_eligible,
        "affiliateEligible": agreement.affiliate_eligible, "bundleEligible": agreement.bundle_eligible,
        "sponsorshipTerms": agreement.sponsorship_terms, "purchasingArrangement": agreement.purchasing_arrangement,
        "supportContact": agreement.support_contact, "refundTermsUrl": agreement.refund_terms_url,
        "certificateIssuer": agreement.certificate_issuer, "internalNotes": agreement.internal_notes,
        "statusReason": agreement.status_reason,
        "createdBy": agreement.created_by.full_name if agreement.created_by else None,
        "approvedBy": agreement.approved_by.full_name if agreement.approved_by else None,
        "approvedAt": _iso(agreement.approved_at),
        "activatedBy": agreement.activated_by.full_name if agreement.activated_by else None,
        "activatedAt": _iso(agreement.activated_at), "endedAt": _iso(agreement.ended_at),
        "problems": agreement_problems(agreement) if agreement.status == "draft" else [],
        "createdAt": _iso(agreement.created_at), "updatedAt": _iso(agreement.updated_at),
    }


def contract_status(partner):
    statuses = [effective_status(a) for a in partner.agreements]
    for status in ("active", "scheduled", "suspended", "approved", "draft", "expired", "terminated", "superseded"):
        if status in statuses:
            return status
    return "none"


def partner_payload(partner, detail=False):
    org = partner.organization
    payload = {
        "id": partner.id, "organization": {"id": org.id, "name": org.name, "slug": org.slug, "status": org.status},
        "partnershipModel": partner.partnership_model, "status": partner.status,
        "statusReason": partner.status_reason, "statusChangedAt": _iso(partner.status_changed_at),
        "contractStatus": contract_status(partner), "currencies": list(partner.currencies or []),
        "financiallyEligible": partner.financially_eligible, "payoutEligible": partner.payout_eligible,
        "effectiveFrom": _iso(partner.effective_from), "effectiveTo": _iso(partner.effective_to),
        "updatedAt": _iso(partner.updated_at),
    }
    if detail:
        payload.update({
            "partnershipInquiryId": partner.partnership_inquiry_id,
            "primaryContactName": partner.primary_contact_name, "primaryContactEmail": partner.primary_contact_email,
            "primaryContactPhone": partner.primary_contact_phone, "businessEmail": partner.business_email,
            "businessPhone": partner.business_phone, "businessAddress": partner.business_address,
            "internalNotes": partner.internal_notes,
            "allowedTransitions": list(PARTNER_STATUS_TRANSITIONS.get(partner.status, ())),
            "members": [{"id": m.id, "userId": m.user_id, "name": m.user.full_name, "email": m.user.email,
                         "role": m.role, "addedAt": _iso(m.created_at)} for m in partner.members],
            "agreements": [agreement_payload(a) for a in partner.agreements],
            "programs": [{"id": p.id, "title": p.title, "slug": p.slug, "status": p.status,
                          "accessType": p.access_type}
                         for p in LearningProgram.query.filter_by(provider_organization_id=org.id)
                         .order_by(LearningProgram.title).all()],
        })
    return payload
