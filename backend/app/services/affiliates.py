"""Batch D6a: affiliates, agreements, referral attribution, conversions,
commissions, review and balances. See AFFILIATES.md.

Money rules
  commission  = floor(amount_paid * bps / 10000)   (percentage), or the
                agreement's fixed amount for that currency
  amount_paid = what Paystack verified (after any discount); a referral
                NEVER changes the price, the currency or any permission.
  cap         = the commission can never exceed the revenue available to
                whoever bears it: the whole amount paid for a WSF item; for
                a partner course, WSF's share (bearer wsf), the partner's
                share (bearer partner) or both in proportion (shared). A
                capped commission is flagged on the conversion.
  returns     = refunds and chargebacks reverse the commission pro rata
                (floor), re-derived from the cumulative total each time, so
                a full refund reverses exactly the whole commission.

Attribution (owner decision O35, default pending approval)
  - A code typed at checkout ("checkout_code") always wins over a link.
  - Otherwise the most recent referral link wins ("link"), if it was
    followed within the agreement's attribution period.
  - Link attribution is kept in page memory only; it survives a reload or a
    later visit ONLY when the visitor allowed Marketing cookies (the
    browser keeps it; withdrawal deletes it). No fingerprinting, no IP.
  - A link code that is no longer valid is silently ignored (the purchase
    goes ahead with no referral); a code TYPED at checkout that isn't valid
    is refused with a reason, like a discount code.
  - The buyer's own code never earns them a commission (self-referral).

Commissions are recorded only from VERIFIED payments, inside the same
locked transaction as the purchase (one conversion per payment: unique).
Clicks, checkout starts, failed or abandoned payments earn nothing.
"""
import datetime as dt
import re
import secrets

from flask import current_app
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.affiliates import (
    AFFILIATE_KINDS,
    AFFILIATE_TRANSITIONS,
    TARGET_TYPES,
    Affiliate,
    AffiliateAgreement,
    AffiliateCode,
    AffiliateConversion,
    AffiliateVisitDaily,
)
from app.models.finance import LedgerEntry
from app.models.partners import BPS_TOTAL
from app.services.audit import log_action
from app.services.commerce_activation import is_enabled
from app.utils.responses import ApiError

SUPPORTED_CURRENCIES = ("KES", "USD")
CODE_RE = re.compile(r"^[A-Z0-9][A-Z0-9-]{2,30}[A-Z0-9]$")
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I
AFFILIATE_ENTRY_TYPES = ("commission_allocation", "commission_reversal", "refund_adjustment",
                         "chargeback_adjustment", "chargeback_reversal")
CLOCK_SKEW = dt.timedelta(minutes=10)


def _now():
    return dt.datetime.now(dt.timezone.utc)


def _err(message, status=422, code="validation_error", **errors):
    raise ApiError(message, status, code=code, errors=errors or None)


def _text(value, limit):
    return (value.strip()[:limit] or None) if isinstance(value, str) else None


# --- parties ----------------------------------------------------------------------------------------

def lock_affiliate(affiliate_id):
    """Row lock for every balance-changing step (payouts, ledger posts)."""
    affiliate = Affiliate.query.with_for_update().populate_existing().filter_by(id=affiliate_id).one_or_none()
    if affiliate is None:
        _err("Affiliate not found.", 404, "not_found")
    return affiliate


def affiliate_display_name(affiliate_id):
    affiliate = db.session.get(Affiliate, affiliate_id)
    return affiliate.display_name if affiliate else f"Affiliate {affiliate_id}"


def active_agreement(affiliate, today=None):
    """The active agreement that applies today, or None."""
    today = today or _now().date()
    agreement = AffiliateAgreement.query.filter_by(affiliate_id=affiliate.id, status="active").first()
    if agreement is None:
        return None
    if agreement.effective_from and agreement.effective_from > today:
        return None
    if agreement.expires_on and agreement.expires_on < today:
        return None
    return agreement


def minimum_payout(affiliate_id, currency):
    """From the active (else most recently activated) agreement; None means
    no minimum was agreed (never a built-in default)."""
    rows = AffiliateAgreement.query.filter(AffiliateAgreement.affiliate_id == affiliate_id,
                                           AffiliateAgreement.status != "draft") \
        .order_by((AffiliateAgreement.status == "active").desc(), AffiliateAgreement.activated_at.desc().nullslast(),
                  AffiliateAgreement.id.desc()).all()
    for agreement in rows:
        value = (agreement.minimum_payout or {}).get(currency)
        if value is not None:
            return int(value)
    return None


def affiliate_payout_rules(affiliate_id, currency):
    """Called by payouts.propose_payout for party_type 'affiliate'. Locks the
    affiliate and returns (affiliate, minimum_or_None) or refuses."""
    if not is_enabled("affiliatePayouts"):
        _err("Affiliate payouts are switched off (Commerce activation).", 409, "feature_disabled")
    affiliate = lock_affiliate(affiliate_id)
    if affiliate.status != "approved":
        _err(f"A {affiliate.status} affiliate can't be paid. Resolve the status first.", 409, "affiliate_not_active")
    if not affiliate.payout_eligible:
        _err("This affiliate isn't marked payout-eligible.", 409, "not_payout_eligible")
    return affiliate, minimum_payout(affiliate_id, currency)


# --- onboarding -------------------------------------------------------------------------------------

def _kind(value):
    if value not in AFFILIATE_KINDS:
        _err("Choose a valid affiliate type.", kind=list(AFFILIATE_KINDS))
    return value


def _url(value):
    value = _text(value, 500)
    if value and not re.match(r"^https://[^\s/]+\.[^\s]+$", value):
        _err("The website must be a full https:// address.", websiteUrl=["Invalid."])
    return value


def apply(user, data):
    """Self-service application by a signed-in member."""
    if not is_enabled("affiliateProgram"):
        _err("The affiliate programme isn't open.", 409, "feature_disabled")
    if Affiliate.query.filter_by(user_id=user.id).first() is not None:
        _err("You have already applied.", 409, "already_applied")
    name = _text(data.get("displayName"), 120)
    note = _text(data.get("applicationNote"), 4000)
    if not name or not note:
        _err("Give a public name and tell us how you would refer people.",
             displayName=[] if name else ["Required."], applicationNote=[] if note else ["Required."])
    affiliate = Affiliate(user_id=user.id, display_name=name, kind=_kind(data.get("kind")), status="applied",
                          application_note=note, website_url=_url(data.get("websiteUrl")), status_changed_at=_now())
    db.session.add(affiliate)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        _err("You have already applied.", 409, "already_applied")
    log_action(user, "affiliate.applied", "Affiliate", affiliate.id)
    return affiliate


def create_affiliate(data, actor):
    """Staff-created record for an EXISTING account (no account is created
    here). Starts as 'applied' so approval is still a separate step."""
    from app.models.user import User

    email = (data.get("email") or "").strip().lower() if isinstance(data.get("email"), str) else ""
    user = User.query.filter(func.lower(User.email) == email).first() if email else None
    if user is None:
        _err("No account has that email. Ask the person to create a WSF account first.", email=["Not found."])
    if Affiliate.query.filter_by(user_id=user.id).first() is not None:
        _err("That account already has an affiliate record.", 409, "already_exists")
    name = _text(data.get("displayName"), 120)
    if not name:
        _err("Give a public name.", displayName=["Required."])
    affiliate = Affiliate(user_id=user.id, display_name=name, kind=_kind(data.get("kind")), status="applied",
                          application_note=_text(data.get("applicationNote"), 4000),
                          website_url=_url(data.get("websiteUrl")),
                          internal_notes=_text(data.get("internalNotes"), 4000), created_by_id=actor.id,
                          status_changed_at=_now())
    _links(affiliate, data)
    db.session.add(affiliate)
    db.session.commit()
    log_action(actor, "affiliate.created", "Affiliate", affiliate.id)
    return affiliate


def _links(affiliate, data):
    from app.models.partners import PartnerProfile
    from app.models.people import Organization

    if "organizationId" in data:
        oid = data.get("organizationId")
        if oid is not None and db.session.get(Organization, oid) is None:
            _err("Organization not found.", organizationId=["Not found."])
        affiliate.organization_id = oid
    if "partnerId" in data:
        pid = data.get("partnerId")
        if pid is not None and db.session.get(PartnerProfile, pid) is None:
            _err("Partner not found.", partnerId=["Not found."])
        affiliate.partner_id = pid  # context only: grants no partner rights


def update_affiliate(affiliate_id, data, actor):
    affiliate = lock_affiliate(affiliate_id)
    if "displayName" in data:
        name = _text(data.get("displayName"), 120)
        if not name:
            _err("Give a public name.", displayName=["Required."])
        affiliate.display_name = name
    if "kind" in data:
        affiliate.kind = _kind(data.get("kind"))
    if "websiteUrl" in data:
        affiliate.website_url = _url(data.get("websiteUrl"))
    if "internalNotes" in data:
        affiliate.internal_notes = _text(data.get("internalNotes"), 4000)
    if "payoutEligible" in data:
        if not actor.has_permission("finance.manage"):
            _err("Only finance staff can change payout eligibility.", 403, "forbidden")
        affiliate.payout_eligible = data.get("payoutEligible") is True
    _links(affiliate, data)
    db.session.commit()
    log_action(actor, "affiliate.updated", "Affiliate", affiliate.id, changes={"fields": sorted(data)})
    return affiliate


def change_status(affiliate_id, to, reason, actor):
    affiliate = lock_affiliate(affiliate_id)
    if to not in AFFILIATE_TRANSITIONS.get(affiliate.status, ()):
        db.session.rollback()
        _err(f"A {affiliate.status} affiliate can't become {to}.", 409, "invalid_transition")
    reason = _text(reason, 500)
    if to in ("suspended", "terminated", "rejected") and not reason:
        db.session.rollback()
        _err("Give a reason.", reason=["Required."])
    previous = affiliate.status
    affiliate.status, affiliate.status_reason, affiliate.status_changed_at = to, reason, _now()
    affiliate.reviewed_by_id = actor.id
    if to == "terminated":
        AffiliateAgreement.query.filter_by(affiliate_id=affiliate.id, status="active").update(
            {"status": "terminated", "ended_at": _now(), "end_reason": reason}, synchronize_session=False)
        AffiliateCode.query.filter_by(affiliate_id=affiliate.id, status="active").update(
            {"status": "retired", "retired_at": _now()}, synchronize_session=False)
    db.session.commit()
    log_action(actor, f"affiliate.{to}", "Affiliate", affiliate.id, changes={"from": previous, "reason": reason})
    return affiliate


# --- agreements -------------------------------------------------------------------------------------

AGREEMENT_FIELDS = {"commissionKind", "commissionBps", "commissionFixed", "currencies", "scope", "targets",
                    "partnerCoursesEligible", "attributionDays", "holdingDays", "minimumPayout", "payoutTerms",
                    "termsDocumentReference", "effectiveFrom", "expiresOn", "recurringCommission", "basis"}


def _minor_map(value, field):
    if value in (None, {}):
        return None
    if not isinstance(value, dict):
        _err(f"{field} must map a currency to a whole number of minor units.", **{field: ["Invalid."]})
    out = {}
    for cur, amount in value.items():
        if cur not in SUPPORTED_CURRENCIES or isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
            _err(f"{field} must map KES or USD to a whole number above zero.", **{field: ["Invalid."]})
        out[cur] = amount
    return out


def _int_or_none(value, field, low, high):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        _err(f"{field} must be a whole number from {low} to {high}.", **{field: ["Invalid."]})
    return value


def _date(value, field):
    if value in (None, ""):
        return None
    try:
        return dt.date.fromisoformat(value)
    except (TypeError, ValueError):
        _err(f"{field} must be a date (YYYY-MM-DD).", **{field: ["Invalid."]})


def _targets(value):
    if not isinstance(value, list):
        _err("targets must be a list.", targets=["Invalid."])
    out, seen = [], set()
    for t in value:
        if not isinstance(t, dict) or t.get("type") not in TARGET_TYPES or isinstance(t.get("id"), bool) \
                or not isinstance(t.get("id"), int):
            _err("Each target needs a type (resource, course or bundle) and an id.", targets=["Invalid."])
        key = (t["type"], t["id"])
        if key in seen:
            continue
        seen.add(key)
        if _load_target(*key) is None:
            _err(f"{t['type'].capitalize()} {t['id']} not found.", targets=["Not found."])
        out.append({"type": t["type"], "id": t["id"]})
    return out


def _apply_agreement_fields(agreement, data):
    unknown = set(data) - AGREEMENT_FIELDS
    if unknown:
        _err("Unknown fields: " + ", ".join(sorted(unknown)), fields=sorted(unknown))
    if data.get("recurringCommission") not in (None, False):
        _err("Recurring commission isn't available until the owner approves it.", 422, "recurring_not_approved")
    if "basis" in data and data["basis"] != "amount_paid":
        _err("The only commission basis is the amount paid.", basis=["Invalid."])
    if "commissionKind" in data:
        if data["commissionKind"] not in ("percentage", "fixed"):
            _err("commissionKind must be percentage or fixed.", commissionKind=["Invalid."])
        agreement.commission_kind = data["commissionKind"]
    if "commissionBps" in data:
        agreement.commission_bps = _int_or_none(data["commissionBps"], "commissionBps", 1, BPS_TOTAL)
    if "commissionFixed" in data:
        agreement.commission_fixed = _minor_map(data["commissionFixed"], "commissionFixed")
    if "currencies" in data:
        cur = data["currencies"]
        if not isinstance(cur, list) or not set(cur) <= set(SUPPORTED_CURRENCIES):
            _err("currencies must be KES and/or USD.", currencies=["Invalid."])
        agreement.currencies = [c for c in SUPPORTED_CURRENCIES if c in cur]
    if "scope" in data:
        if data["scope"] not in ("all", "selected"):
            _err("scope must be all or selected.", scope=["Invalid."])
        agreement.scope = data["scope"]
    if "targets" in data:
        agreement.targets = _targets(data["targets"])
    if "partnerCoursesEligible" in data:
        agreement.partner_courses_eligible = data["partnerCoursesEligible"] is True
    if "attributionDays" in data:
        agreement.attribution_days = _int_or_none(data["attributionDays"], "attributionDays", 1, 3650)
    if "holdingDays" in data:
        agreement.holding_days = _int_or_none(data["holdingDays"], "holdingDays", 0, 3650)
    if "minimumPayout" in data:
        agreement.minimum_payout = _minor_map(data["minimumPayout"], "minimumPayout")
    if "payoutTerms" in data:
        agreement.payout_terms = _text(data["payoutTerms"], 4000)
    if "termsDocumentReference" in data:
        agreement.terms_document_reference = _text(data["termsDocumentReference"], 200)
    if "effectiveFrom" in data:
        agreement.effective_from = _date(data["effectiveFrom"], "effectiveFrom")
    if "expiresOn" in data:
        agreement.expires_on = _date(data["expiresOn"], "expiresOn")


def agreement_problems(agreement):
    """What still stops activation. Every commercial value must have been
    entered from the approved agreement; nothing is defaulted."""
    problems = []
    if agreement.commission_kind == "percentage" and not agreement.commission_bps:
        problems.append("Enter the approved commission rate.")
    if agreement.commission_kind == "fixed":
        missing = [c for c in agreement.currencies or [] if c not in (agreement.commission_fixed or {})]
        if missing or not agreement.commission_fixed:
            problems.append("Enter the approved fixed commission for every currency.")
    if not agreement.currencies:
        problems.append("Choose at least one currency.")
    if agreement.scope == "selected" and not agreement.targets:
        problems.append("Choose the eligible items, or make every eligible item count.")
    if agreement.attribution_days is None:
        problems.append("Enter the approved attribution period.")
    if agreement.holding_days is None:
        problems.append("Enter the approved holding period (0 if none).")
    if not agreement.effective_from:
        problems.append("Enter the effective date.")
    if agreement.expires_on and agreement.effective_from and agreement.expires_on < agreement.effective_from:
        problems.append("The expiry date is before the effective date.")
    if not agreement.terms_document_reference:
        problems.append("Enter the signed agreement's reference.")
    return problems


def create_agreement(affiliate_id, data, actor):
    affiliate = lock_affiliate(affiliate_id)
    if affiliate.status in ("terminated", "rejected"):
        db.session.rollback()
        _err("This affiliate can't have new agreements.", 409, "affiliate_closed")
    version = (db.session.query(func.max(AffiliateAgreement.version))
               .filter_by(affiliate_id=affiliate.id).scalar() or 0) + 1
    agreement = AffiliateAgreement(affiliate_id=affiliate.id, version=version,
                                   reference=f"AFF-{affiliate.id}-v{version}", status="draft",
                                   commission_kind="percentage", currencies=[], targets=[], scope="selected",
                                   created_by_id=actor.id)
    _apply_agreement_fields(agreement, data)
    db.session.add(agreement)
    db.session.commit()
    log_action(actor, "affiliate_agreement.created", "AffiliateAgreement", agreement.id)
    return agreement


def _locked_agreement(agreement_id):
    agreement = db.session.get(AffiliateAgreement, agreement_id)
    if agreement is None:
        _err("Agreement not found.", 404, "not_found")
    lock_affiliate(agreement.affiliate_id)
    return AffiliateAgreement.query.with_for_update().populate_existing().filter_by(id=agreement_id).one()


def update_agreement(agreement_id, data, actor):
    agreement = _locked_agreement(agreement_id)
    if agreement.status != "draft":
        db.session.rollback()
        _err("Approved terms are frozen. Create a new version instead.", 409, "agreement_frozen")
    _apply_agreement_fields(agreement, data)
    db.session.commit()
    log_action(actor, "affiliate_agreement.updated", "AffiliateAgreement", agreement.id,
               changes={"fields": sorted(data)})
    return agreement


def activate_agreement(agreement_id, actor):
    if not actor.has_permission("finance.approve"):
        _err("Only a financial approver can activate commission terms.", 403, "forbidden")
    agreement = _locked_agreement(agreement_id)
    if agreement.status != "draft":
        db.session.rollback()
        _err(f"A {agreement.status} agreement can't be activated.", 409, "invalid_transition")
    if agreement.affiliate.status != "approved":
        db.session.rollback()
        _err("Approve the affiliate first.", 409, "affiliate_not_active")
    problems = agreement_problems(agreement)
    if problems:
        db.session.rollback()
        _err("This agreement isn't complete.", 422, "agreement_incomplete", problems=problems)
    previous = AffiliateAgreement.query.filter_by(affiliate_id=agreement.affiliate_id, status="active").all()
    for row in previous:
        row.status, row.ended_at, row.end_reason = "superseded", _now(), f"Superseded by v{agreement.version}"
    db.session.flush()
    agreement.status, agreement.activated_at, agreement.activated_by_id = "active", _now(), actor.id
    db.session.commit()
    log_action(actor, "affiliate_agreement.activated", "AffiliateAgreement", agreement.id,
               changes={"superseded": [r.id for r in previous]})
    return agreement


def end_agreement(agreement_id, reason, actor):
    agreement = _locked_agreement(agreement_id)
    if agreement.status != "active":
        db.session.rollback()
        _err("Only an active agreement can be ended.", 409, "invalid_transition")
    reason = _text(reason, 500)
    if not reason:
        db.session.rollback()
        _err("Give a reason.", reason=["Required."])
    agreement.status, agreement.ended_at, agreement.end_reason = "terminated", _now(), reason
    db.session.commit()
    log_action(actor, "affiliate_agreement.ended", "AffiliateAgreement", agreement.id, changes={"reason": reason})
    return agreement


def agreement_terms(agreement):
    """The frozen terms a conversion is calculated with."""
    return {
        "agreementId": agreement.id, "reference": agreement.reference, "version": agreement.version,
        "affiliateId": agreement.affiliate_id, "commissionKind": agreement.commission_kind,
        "commissionBps": agreement.commission_bps, "commissionFixed": dict(agreement.commission_fixed or {}),
        "basis": agreement.basis, "currencies": list(agreement.currencies or []), "scope": agreement.scope,
        "partnerCoursesEligible": agreement.partner_courses_eligible,
        "attributionDays": agreement.attribution_days, "holdingDays": agreement.holding_days,
        "minimumPayout": dict(agreement.minimum_payout or {}),
        "termsDocumentReference": agreement.terms_document_reference,
        "recurring": False,
    }


# --- codes ------------------------------------------------------------------------------------------

def normalize_code(raw):
    return raw.strip().upper() if isinstance(raw, str) else ""


def _random_code():
    return "WSF-" + "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))


def create_code(affiliate_id, requested, actor):
    """Staff only. A requested code must be a neutral word (letters, digits,
    hyphens): it is public, so no email, phone, name of a private person or
    secret. Codes are never reused, even after retirement."""
    affiliate = lock_affiliate(affiliate_id)
    if affiliate.status in ("terminated", "rejected"):
        db.session.rollback()
        _err("This affiliate can't have codes.", 409, "affiliate_closed")
    code = normalize_code(requested) if requested else _random_code()
    if not CODE_RE.match(code):
        db.session.rollback()
        _err("Use 4 to 32 letters, digits or hyphens.", code=["Invalid."])
    if re.search(r"\d{7,}", code):
        db.session.rollback()
        _err("A code can't contain a long number (it could be a phone or account number).", code=["Invalid."])
    row = AffiliateCode(affiliate_id=affiliate.id, code=code, status="active", created_by_id=actor.id)
    db.session.add(row)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        _err("That code is already taken.", 409, "code_exists")
    log_action(actor, "affiliate_code.created", "AffiliateCode", row.id, changes={"code": code})
    return row


def retire_code(code_id, actor):
    row = db.session.get(AffiliateCode, code_id)
    if row is None:
        _err("Code not found.", 404, "not_found")
    if row.status == "retired":
        return row
    row.status, row.retired_at = "retired", _now()
    db.session.commit()
    log_action(actor, "affiliate_code.retired", "AffiliateCode", row.id, changes={"code": row.code})
    return row


def lookup_code(raw):
    """(code_row, affiliate, agreement) for a usable code, else None."""
    code = normalize_code(raw)
    if not CODE_RE.match(code):
        return None
    row = AffiliateCode.query.filter_by(code=code, status="active").first()
    if row is None or row.affiliate.status != "approved":
        return None
    agreement = active_agreement(row.affiliate)
    if agreement is None:
        return None
    return row, row.affiliate, agreement


# --- items ------------------------------------------------------------------------------------------

def _load_target(target_type, target_id):
    from app.models.bundles import CourseBundle
    from app.models.learning import LearningProgram
    from app.models.resource import Resource

    model = {"resource": Resource, "course": LearningProgram, "bundle": CourseBundle}[target_type]
    return db.session.get(model, target_id)


def item_info(target_type, item):
    """(title, public path) for an item, or (title, None)."""
    if target_type == "bundle":
        product = getattr(item, "product", None)
        return (product.title if product else f"Bundle {item.id}",
                f"/shop/{product.slug}" if product is not None and product.slug else None)
    if target_type == "course":
        return item.title, f"/learning/{item.slug}"
    return item.name, f"/resources/{item.slug}"


def target_of(item):
    from app.services.discounts import target_for

    return target_for(item)


def item_eligibility(agreement, item, currency):
    """None when the agreement covers this item and currency, else why not."""
    target_type, target_id, partner = target_of(item)
    if currency not in (agreement.currencies or []):
        return "currency"
    if agreement.scope == "selected" and {"type": target_type, "id": target_id} not in (agreement.targets or []):
        return "item"
    if partner:
        # Both sides must have approved it: the affiliate agreement AND the
        # partner agreement (affiliate_eligible + a named commission bearer).
        if not agreement.partner_courses_eligible:
            return "partner"
        from app.services.partners import covering_agreement

        pa = covering_agreement(item)
        if pa is None or not pa.affiliate_eligible or not pa.affiliate_commission_bearer:
            return "partner"
    return None


def eligible_items(agreement):
    """What an affiliate may link to: listed targets, or (scope all) every
    item currently on sale that the agreement could cover."""
    from app.models.learning import LearningProgram
    from app.models.resource import Resource

    if agreement is None:
        return []
    if agreement.scope == "selected":
        pairs = [(t["type"], _load_target(t["type"], t["id"])) for t in agreement.targets or []]
    else:
        pairs = [("course", p) for p in LearningProgram.query.filter_by(access_type="product", status="published")
                 .order_by(LearningProgram.title).limit(200)]
        pairs += [("resource", r) for r in Resource.query.filter_by(access_type="premium", status="published")
                  .order_by(Resource.name).limit(200)]
    out = []
    for target_type, item in pairs:
        if item is None:
            continue
        if target_type == "course" and item.provider_organization_id is not None \
                and not agreement.partner_courses_eligible:
            continue
        title, path = item_info(target_type, item)
        if path:
            out.append({"type": target_type, "id": item.id, "title": title, "path": path})
    return out


# --- commission arithmetic --------------------------------------------------------------------------

def raw_commission(terms, currency, amount_paid):
    if terms["commissionKind"] == "fixed":
        return int((terms.get("commissionFixed") or {}).get(currency) or 0)
    return amount_paid * int(terms["commissionBps"]) // BPS_TOTAL


def commission_cap(charged, partner_bps=None, bearer="wsf"):
    """The most commission the bearer's revenue can carry. WSF item: the
    whole amount paid. Partner course: see module docstring. Mirrors
    ledger.recognize_partner_sale's split so the partner_sales check
    (partner + wsf + commission = charged, none negative) always holds."""
    if partner_bps is None:
        return charged
    gross_partner = charged * partner_bps // BPS_TOTAL
    if bearer == "partner":
        return gross_partner
    if bearer == "wsf":
        return charged - gross_partner
    # shared: largest c with wsf share >= 0 and partner part <= partner share
    low, high = 0, charged
    while low < high:
        mid = (low + high + 1) // 2
        part = mid * partner_bps // BPS_TOTAL
        if part <= gross_partner and charged - mid - (gross_partner - part) >= 0:
            low = mid
        else:
            high = mid - 1
    return low


# --- checkout attribution ---------------------------------------------------------------------------

def _parse_time(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=dt.timezone.utc)


def _email_key(email):
    """Lower-case, without a +tag, for a self-referral SIGNAL only."""
    if not isinstance(email, str) or "@" not in email:
        return None
    local, _, domain = email.strip().lower().partition("@")
    return f"{local.split('+', 1)[0]}@{domain}"


def parse_referral(raw):
    """{'code', 'source', 'capturedAt'} from a checkout body; None if absent."""
    if raw in (None, "", {}):
        return None
    if isinstance(raw, str):
        return {"code": raw, "source": "checkout_code"}
    if not isinstance(raw, dict):
        return None
    source = "link" if raw.get("source") == "link" else "checkout_code"
    return {"code": raw.get("code"), "source": source, "capturedAt": raw.get("capturedAt")}


def attach_referral(payment, referral, *, user, item):
    """Validate a referral at checkout start and freeze its terms on the
    payment. Runs AFTER any discount so the commission uses the amount
    actually charged. Never changes payment.amount_subunits."""
    if not referral or not referral.get("code"):
        return None
    explicit = referral.get("source") != "link"

    def refuse(message, error_code="referral_invalid"):
        if explicit:
            raise ApiError(message, 422, code=error_code, errors={"referralCode": [message]})
        current_app.logger.info("affiliate link referral ignored at checkout: %s", error_code)
        return None

    if not is_enabled("affiliateProgram"):
        return refuse("Referral codes aren't in use.", "referrals_disabled")
    found = lookup_code(referral["code"])
    if found is None:
        return refuse("That referral code isn't valid.")
    code_row, affiliate, agreement = found
    now = _now()
    if not explicit:
        captured = _parse_time(referral.get("capturedAt"))
        if captured is None or captured > now + CLOCK_SKEW \
                or captured < now - dt.timedelta(days=agreement.attribution_days):
            return refuse("That referral link has expired.", "referral_expired")
    reason = item_eligibility(agreement, item, payment.currency)
    if reason:
        return refuse("That referral code doesn't apply to this purchase.", "referral_not_eligible")
    if user is not None and affiliate.user_id == user.id:
        return refuse("Your own referral code can't be used on your own purchase.", "self_referral")
    affiliate_email = affiliate.user.email if affiliate.user is not None else None
    if user is None and affiliate_email and (payment.customer_email or "").strip().lower() == affiliate_email.lower():
        return refuse("Your own referral code can't be used on your own purchase.", "self_referral")

    terms = agreement_terms(agreement)
    charged = payment.amount_subunits
    target_type, target_id, partner = target_of(item)
    bearer, partner_bps = "wsf", None
    commercial = payment.commercial_snapshot or None
    if partner:
        if not commercial or commercial.get("kind") != "partner_sale":
            return refuse("That referral code doesn't apply to this purchase.", "referral_not_eligible")
        bearer = commercial["terms"].get("affiliateCommissionBearer") or "wsf"
        partner_bps = commercial["terms"]["partnerShareBps"]
    commission = raw_commission(terms, payment.currency, charged)
    cap = commission_cap(charged, partner_bps, bearer)
    capped = commission > cap
    commission = min(commission, cap)
    title, _ = item_info(target_type, item)
    payment.affiliate_snapshot = {
        "affiliateId": affiliate.id, "codeId": code_row.id, "code": code_row.code,
        "source": "checkout_code" if explicit else "link", "attributedAt": now.isoformat(),
        "capturedAt": referral.get("capturedAt") if not explicit else None,
        "terms": terms, "targetType": target_type, "targetId": target_id, "targetTitle": title,
        "commissionMinor": commission, "commissionCapped": capped, "bearer": bearer,
    }
    if partner and commission:
        # The partner sale split reads this at recognition (ledger.py).
        payment.commercial_snapshot = {**commercial, "affiliateCommissionMinor": commission}
    return payment.affiliate_snapshot


# --- recognition (inside consume_verified_resource_payment's transaction) ---------------------------

def _review_flags(affiliate, payment, now):
    flags = []
    if affiliate.status != "approved":
        flags.append("affiliate_not_active")
    affiliate_key = _email_key(affiliate.user.email) if affiliate.user is not None else None
    if affiliate_key and _email_key(payment.customer_email) == affiliate_key:
        flags.append("possible_self_referral")
    from app.models.resource import ResourcePayment

    recent = AffiliateConversion.query.join(
        ResourcePayment, ResourcePayment.id == AffiliateConversion.resource_payment_id).filter(
        AffiliateConversion.affiliate_id == affiliate.id,
        AffiliateConversion.recognized_at >= now - dt.timedelta(hours=24),
        AffiliateConversion.recognized_at <= now + dt.timedelta(hours=24))
    buyer = (ResourcePayment.user_id == payment.user_id) if payment.user_id is not None \
        else (func.lower(ResourcePayment.customer_email) == (payment.customer_email or "").lower())
    if recent.filter(buyer).first() is not None:
        flags.append("repeat_buyer")
    threshold = current_app.config.get("AFFILIATE_REVIEW_HOURLY_THRESHOLD", 20)  # review signal only
    if threshold and AffiliateConversion.query.filter(
            AffiliateConversion.affiliate_id == affiliate.id,
            AffiliateConversion.recognized_at >= now - dt.timedelta(hours=1),
            AffiliateConversion.recognized_at <= now + dt.timedelta(hours=1)).count() >= int(threshold):
        flags.append("high_volume")
    return flags


def recognize_conversion(payment):
    """One conversion per verified payment with a referral snapshot. A
    replay or a race returns the existing conversion. The caller commits."""
    snap = payment.affiliate_snapshot or None
    if not snap:
        return None
    existing = AffiliateConversion.query.filter_by(resource_payment_id=payment.id).first()
    if existing is not None:
        return existing
    from app.models.finance import PartnerSale

    affiliate = lock_affiliate(snap["affiliateId"])
    now = _now()
    terms = snap["terms"]
    commission = int(snap["commissionMinor"])
    charged = payment.amount_subunits
    if commission > charged:  # never: the snapshot was capped at checkout
        commission = charged
    recognized = payment.paid_at or payment.verified_at or now
    # Signals are measured around the payment's own time.
    flags = _review_flags(affiliate, payment, recognized)
    if snap.get("commissionCapped"):
        flags.append("commission_capped")
    sale = PartnerSale.query.filter_by(resource_payment_id=payment.id).first()
    conversion = AffiliateConversion(
        resource_payment_id=payment.id, payment_reference=payment.reference, affiliate_id=affiliate.id,
        agreement_id=terms["agreementId"], agreement_version=terms["version"], terms_snapshot=terms,
        code=snap["code"], attribution_source=snap["source"], target_type=snap["targetType"],
        target_id=snap["targetId"], target_title=(snap.get("targetTitle") or "")[:300] or None,
        currency=payment.currency, charged_minor=charged, commission_minor=commission,
        commission_capped=bool(snap.get("commissionCapped")), bearer=snap.get("bearer") or "wsf",
        partner_sale_id=sale.id if sale is not None else None, recognized_at=recognized,
        available_at=recognized + dt.timedelta(days=int(terms.get("holdingDays") or 0)),
        review_status="held" if [f for f in flags if f != "commission_capped"] else "clear", flags=flags,
    )
    try:
        with db.session.begin_nested():
            db.session.add(conversion)
    except IntegrityError:
        return AffiliateConversion.query.filter_by(resource_payment_id=payment.id).one()
    _post(conversion, "commission_allocation", f"aff:{payment.reference}:commission", commission,
          memo=f"Agreement {terms['reference']} v{terms['version']}")
    return conversion


# --- returns, review and the re-derived commission ----------------------------------------------------

def _post(conversion, entry_type, key, amount, actor=None, memo=None):
    from app.services.ledger import post_entry

    return post_entry(party_type="affiliate", party_id=conversion.affiliate_id, currency=conversion.currency,
                      entry_type=entry_type, amount_minor=amount, idempotency_key=key,
                      source_reference=conversion.payment_reference, memo=memo, actor=actor,
                      affiliate_conversion_id=conversion.id)


def returned_minor(conversion):
    """(refunded, charged_back) to the buyer so far, from the records that
    already exist for the purchase (never a second refund record)."""
    from app.models.bundles import PurchasePartialRefund
    from app.models.finance import PartnerSale, SaleAdjustment
    from app.models.resource import ResourcePayment, ResourcePurchase

    payment = db.session.get(ResourcePayment, conversion.resource_payment_id)
    purchase = db.session.get(ResourcePurchase, payment.purchase_id) if payment and payment.purchase_id else None
    charged = conversion.charged_minor
    full = charged if purchase is not None and purchase.status == "refunded" else 0
    partial = int(db.session.query(func.coalesce(func.sum(PurchasePartialRefund.amount_minor), 0)).filter(
        PurchasePartialRefund.purchase_id == purchase.id).scalar()) if purchase is not None else 0
    sale_refund, sale_cb, cb = 0, 0, 0
    if conversion.partner_sale_id is not None:
        sale = db.session.get(PartnerSale, conversion.partner_sale_id)
        for kind, total in db.session.query(SaleAdjustment.kind, func.sum(SaleAdjustment.amount_minor)).filter(
                SaleAdjustment.sale_id == sale.id).group_by(SaleAdjustment.kind):
            if kind == "refund":
                sale_refund = int(total)
            elif sale.dispute_status != "won":
                sale_cb = int(total)
        cb = sale_cb
    elif conversion.dispute_status in ("open", "lost"):
        cb = conversion.chargeback_minor or 0
    refunded = min(charged, max(full, partial, sale_refund))
    return refunded, min(charged - refunded, cb)


def desired_commission(conversion):
    if conversion.review_status == "rejected":
        return 0
    refunded, charged_back = returned_minor(conversion)
    commission, charged = conversion.commission_minor, conversion.charged_minor
    reversed_ = commission * min(charged, refunded + charged_back) // charged
    return commission - reversed_


def posted_commission(conversion):
    return int(db.session.query(func.coalesce(func.sum(LedgerEntry.amount_minor), 0)).filter(
        LedgerEntry.affiliate_conversion_id == conversion.id).scalar())


def sync_conversion(conversion, entry_type, key, actor=None, memo=None):
    """Post the difference between what the commission should now be and
    what the ledger holds. Idempotent per event key."""
    delta = desired_commission(conversion) - posted_commission(conversion)
    if delta == 0:
        return None
    return _post(conversion, entry_type, f"aff:{conversion.id}:{key}", delta, actor=actor, memo=memo)


def _conversion_for_payment(payment):
    if payment is None:
        return None
    return AffiliateConversion.query.filter_by(resource_payment_id=payment.id).first()


def on_purchase_refunded(purchase, key, actor=None):
    """Hook: a full refund or a partial refund was recorded for a purchase
    (caller commits)."""
    from app.models.resource import ResourcePayment

    payment = ResourcePayment.query.filter_by(purchase_id=purchase.id).order_by(ResourcePayment.id).first()
    conversion = _conversion_for_payment(payment)
    if conversion is None:
        return None
    lock_affiliate(conversion.affiliate_id)
    return sync_conversion(conversion, "refund_adjustment", key, actor=actor, memo="Customer refund")


def on_partner_sale_changed(sale, key, entry_type, actor=None):
    """Hook: a partner sale refund, chargeback or dispute outcome."""
    conversion = AffiliateConversion.query.filter_by(partner_sale_id=sale.id).first()
    if conversion is None:
        return None
    lock_affiliate(conversion.affiliate_id)
    return sync_conversion(conversion, entry_type, key, actor=actor)


def _locked_conversion(conversion_id):
    conversion = db.session.get(AffiliateConversion, conversion_id)
    if conversion is None:
        _err("Conversion not found.", 404, "not_found")
    lock_affiliate(conversion.affiliate_id)
    return AffiliateConversion.query.with_for_update().populate_existing().filter_by(id=conversion_id).one()


def review_conversion(conversion_id, action, note, actor):
    """hold / clear / reject. Rejection is final and withdraws the
    commission through the ledger; it needs a note. Nothing here is
    automatic: signals only ever HOLD a conversion for a person."""
    if action not in ("hold", "clear", "reject"):
        _err("action must be hold, clear or reject.", action=["Invalid."])
    note = _text(note, 1000)
    conversion = _locked_conversion(conversion_id)
    if conversion.review_status == "rejected":
        db.session.rollback()
        _err("This conversion was already rejected.", 409, "invalid_transition")
    if action in ("reject", "hold") and not note:
        db.session.rollback()
        _err("Give a note for the affiliate record.", note=["Required."])
    conversion.review_status = {"hold": "held", "clear": "clear", "reject": "rejected"}[action]
    conversion.review_note, conversion.reviewed_by_id, conversion.reviewed_at = note, actor.id, _now()
    db.session.flush()
    if action == "reject":
        sync_conversion(conversion, "commission_reversal", "rejected", actor=actor, memo=note)
    db.session.commit()
    log_action(actor, f"affiliate_conversion.{action}", "AffiliateConversion", conversion.id, changes={"note": note})
    return conversion


def record_chargeback(conversion_id, amount_minor, reference, actor):
    """A chargeback on a NON-partner sale (partner sales record it on the
    partner sale, which updates the commission automatically)."""
    conversion = _locked_conversion(conversion_id)
    if conversion.partner_sale_id is not None:
        db.session.rollback()
        _err("Record this on the partner sale; the commission follows it.", 409, "use_partner_sale")
    if conversion.dispute_status != "none":
        db.session.rollback()
        _err("A chargeback is already on record.", 409, "dispute_exists")
    if isinstance(amount_minor, bool) or not isinstance(amount_minor, int) or \
            not 0 < amount_minor <= conversion.charged_minor:
        db.session.rollback()
        _err("Enter the chargeback amount in minor units (up to the amount paid).", amountMinor=["Invalid."])
    reference = _text(reference, 120)
    if not reference:
        db.session.rollback()
        _err("Give the provider's dispute reference.", reference=["Required."])
    conversion.dispute_status, conversion.chargeback_minor, conversion.chargeback_reference = \
        "open", amount_minor, reference
    db.session.flush()
    sync_conversion(conversion, "chargeback_adjustment", "chargeback", actor=actor, memo=reference)
    db.session.commit()
    log_action(actor, "affiliate_conversion.chargeback", "AffiliateConversion", conversion.id,
               changes={"amountMinor": amount_minor, "reference": reference})
    return conversion


def resolve_chargeback(conversion_id, outcome, actor):
    if outcome not in ("won", "lost"):
        _err("outcome must be won or lost.", outcome=["Invalid."])
    conversion = _locked_conversion(conversion_id)
    if conversion.dispute_status != "open":
        db.session.rollback()
        _err("No open chargeback.", 409, "no_open_dispute")
    conversion.dispute_status = outcome
    db.session.flush()
    if outcome == "won":
        sync_conversion(conversion, "chargeback_reversal", "chargeback_won", actor=actor)
    db.session.commit()
    log_action(actor, f"affiliate_conversion.chargeback_{outcome}", "AffiliateConversion", conversion.id)
    return conversion


# --- balances (always derived from the ledger) ---------------------------------------------------------

def _held_filter(now):
    return ((AffiliateConversion.available_at > now) | (AffiliateConversion.review_status == "held")
            | (AffiliateConversion.dispute_status == "open"))


def affiliate_balances(affiliate_id, currency, now=None):
    now = now or _now()

    def total(column, *types):
        q = db.session.query(func.coalesce(func.sum(column), 0)).filter(
            LedgerEntry.party_type == "affiliate", LedgerEntry.party_id == affiliate_id,
            LedgerEntry.currency == currency)
        if types:
            q = q.filter(LedgerEntry.entry_type.in_(types))
        return int(q.scalar())

    pending_rows = db.session.query(AffiliateConversion.id, func.sum(LedgerEntry.amount_minor)).join(
        LedgerEntry, LedgerEntry.affiliate_conversion_id == AffiliateConversion.id).filter(
        AffiliateConversion.affiliate_id == affiliate_id, AffiliateConversion.currency == currency,
        AffiliateConversion.available_at > now, AffiliateConversion.review_status != "held",
        AffiliateConversion.dispute_status != "open").group_by(AffiliateConversion.id).all()
    held_rows = db.session.query(AffiliateConversion.id, func.sum(LedgerEntry.amount_minor)).join(
        LedgerEntry, LedgerEntry.affiliate_conversion_id == AffiliateConversion.id).filter(
        AffiliateConversion.affiliate_id == affiliate_id, AffiliateConversion.currency == currency,
        (AffiliateConversion.review_status == "held") | (AffiliateConversion.dispute_status == "open")
    ).group_by(AffiliateConversion.id).all()
    pending = sum(max(0, int(v)) for _, v in pending_rows)
    held = sum(max(0, int(v)) for _, v in held_rows)
    outstanding = total(LedgerEntry.amount_minor)
    reserved = total(LedgerEntry.reserved_minor)
    eligible = outstanding - pending - held - reserved
    conversions = AffiliateConversion.query.filter_by(affiliate_id=affiliate_id, currency=currency)
    return {
        "currency": currency,
        "conversionCount": conversions.count(),
        "verifiedSalesMinor": int(conversions.with_entities(
            func.coalesce(func.sum(AffiliateConversion.charged_minor), 0)).scalar()),
        "commissionEarnedMinor": total(LedgerEntry.amount_minor, "commission_allocation"),
        "refundAdjustmentsMinor": total(LedgerEntry.amount_minor, "refund_adjustment"),
        "chargebackAdjustmentsMinor": total(LedgerEntry.amount_minor, "chargeback_adjustment", "chargeback_reversal"),
        "reversalsMinor": total(LedgerEntry.amount_minor, "commission_reversal"),
        "manualAdjustmentsMinor": total(LedgerEntry.amount_minor, "manual_adjustment", "adjustment_reversal"),
        "pendingMinor": pending,
        "heldMinor": held,
        "reservedMinor": reserved,
        "paidMinor": -total(LedgerEntry.amount_minor, "payout_completed"),
        "outstandingMinor": outstanding,
        "eligibleMinor": max(0, eligible),
        "negativeBalanceMinor": min(0, eligible),
        # partner_balances' key, which payouts.py reads
        "earningsMinor": total(LedgerEntry.amount_minor, *AFFILIATE_ENTRY_TYPES),
    }


# --- aggregate visits ------------------------------------------------------------------------------------

def record_visit(raw_code):
    """+1 to today's aggregate count for a usable code. The browser calls
    this only when the visitor allowed analytics. Nothing about the visitor
    is stored."""
    if not is_enabled("affiliateProgram"):
        return False
    found = lookup_code(raw_code)
    if found is None:
        return False
    code_row = found[0]
    today = _now().date()
    stmt = db.text("INSERT INTO affiliate_visit_daily (code_id, day, visits) VALUES (:c, :d, 1) "
                   "ON CONFLICT (code_id, day) DO UPDATE SET visits = affiliate_visit_daily.visits + 1")
    db.session.execute(stmt, {"c": code_row.id, "d": today})
    db.session.commit()
    return True


def visit_totals(affiliate_id, days=90):
    since = _now().date() - dt.timedelta(days=days)
    rows = db.session.query(AffiliateCode.code, func.coalesce(func.sum(AffiliateVisitDaily.visits), 0)).outerjoin(
        AffiliateVisitDaily, (AffiliateVisitDaily.code_id == AffiliateCode.id) & (AffiliateVisitDaily.day >= since)
    ).filter(AffiliateCode.affiliate_id == affiliate_id).group_by(AffiliateCode.code).all()
    return {code: int(n) for code, n in rows}


# --- public settings ---------------------------------------------------------------------------------------

DISCLOSURE_KEY = "affiliate_disclosure"


def disclosure_text():
    from app.models.cms import SiteSetting

    row = db.session.get(SiteSetting, DISCLOSURE_KEY)
    value = row.value if row is not None else None
    return (value.get("text") or None) if isinstance(value, dict) else None


def save_disclosure(text, actor):
    from app.models.cms import SiteSetting

    text = _text(text, 1000)
    row = db.session.get(SiteSetting, DISCLOSURE_KEY)
    if row is None:
        row = SiteSetting(key=DISCLOSURE_KEY)
        db.session.add(row)
    row.value = {"text": text}
    db.session.commit()
    log_action(actor, "affiliate.disclosure_saved", "SiteSetting", None)
    return text


def referral_public(raw_code):
    """What a visitor's browser may learn about a code: whether it is
    usable, the affiliate's public name and the approved disclosure."""
    if not is_enabled("affiliateProgram"):
        return {"valid": False}
    found = lookup_code(raw_code)
    if found is None:
        return {"valid": False}
    code_row, affiliate, agreement = found
    return {"valid": True, "code": code_row.code, "affiliateName": affiliate.display_name,
            "attributionDays": agreement.attribution_days, "disclosure": disclosure_text()}


# --- payloads ----------------------------------------------------------------------------------------------

def _iso(v):
    return v.isoformat() if v else None


def _money(amount, currency):
    from app.services.finance_payloads import amount as fmt

    return fmt(amount, currency)


def affiliate_payload(a, *, staff=True):
    out = {"id": a.id, "displayName": a.display_name, "kind": a.kind, "status": a.status,
           "statusReason": a.status_reason, "statusChangedAt": _iso(a.status_changed_at),
           "websiteUrl": a.website_url, "payoutEligible": a.payout_eligible, "createdAt": _iso(a.created_at)}
    if staff:
        out.update({"userId": a.user_id, "email": a.user.email if a.user else None,
                    "organizationId": a.organization_id, "partnerId": a.partner_id,
                    "applicationNote": a.application_note, "internalNotes": a.internal_notes})
    return out


def agreement_payload(g):
    return {"id": g.id, "affiliateId": g.affiliate_id, "version": g.version, "reference": g.reference,
            "status": g.status, "commissionKind": g.commission_kind, "commissionBps": g.commission_bps,
            "commissionFixed": g.commission_fixed or {}, "basis": g.basis, "currencies": g.currencies or [],
            "scope": g.scope, "targets": g.targets or [], "partnerCoursesEligible": g.partner_courses_eligible,
            "attributionDays": g.attribution_days, "holdingDays": g.holding_days,
            "minimumPayout": g.minimum_payout or {}, "payoutTerms": g.payout_terms,
            "termsDocumentReference": g.terms_document_reference, "recurringCommission": False,
            "effectiveFrom": _iso(g.effective_from), "expiresOn": _iso(g.expires_on),
            "activatedAt": _iso(g.activated_at), "endedAt": _iso(g.ended_at), "endReason": g.end_reason,
            "problems": agreement_problems(g) if g.status == "draft" else []}


def code_payload(c):
    return {"id": c.id, "code": c.code, "status": c.status, "createdAt": _iso(c.created_at),
            "retiredAt": _iso(c.retired_at)}


def conversion_state(c, now=None):
    now = now or _now()
    if c.review_status == "rejected":
        return "reversed"
    if c.review_status == "held" or c.dispute_status == "open":
        return "held"
    if c.available_at > now:
        return "pending"
    return "approved"


def conversion_payload(c, *, staff=True):
    """The affiliate view carries NO buyer data: no email, name, account or
    payment reference. Staff see the payment reference and review state."""
    posted = posted_commission(c)
    out = {"id": c.id, "recognizedAt": _iso(c.recognized_at), "availableAt": _iso(c.available_at),
           "item": {"type": c.target_type, "title": c.target_title}, "currency": c.currency,
           "amountPaid": _money(c.charged_minor, c.currency),
           "commission": _money(c.commission_minor, c.currency),
           "currentCommission": _money(posted, c.currency),
           "adjustments": _money(posted - c.commission_minor, c.currency),
           "state": conversion_state(c), "agreementVersion": c.agreement_version, "code": c.code,
           "source": c.attribution_source}
    if staff:
        out.update({"affiliateId": c.affiliate_id, "paymentReference": c.payment_reference,
                    "reviewStatus": c.review_status, "flags": c.flags or [], "reviewNote": c.review_note,
                    "reviewedAt": _iso(c.reviewed_at), "disputeStatus": c.dispute_status,
                    "chargebackMinor": c.chargeback_minor, "bearer": c.bearer,
                    "commissionCapped": c.commission_capped, "partnerSaleId": c.partner_sale_id})
    return out


def affiliate_for_user(user):
    return Affiliate.query.filter_by(user_id=user.id).first() if user is not None else None
