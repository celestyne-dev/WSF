"""Batch D5: discount codes on the one ResourcePayment checkout.

See app/models/discounts.py for the model and DISCOUNT_CODES.md for the
rules. Everything here is server-side: the client only sends the code
text. The price the code is applied to is the same server price the
checkout would charge without it, and the result is written onto the
payment before Paystack is called. Paystack must then report exactly that
amount (the existing invariant check), or nothing is granted.

Concurrency: applying a code locks the code row (SELECT ... FOR UPDATE)
and keeps it locked until the checkout commits, so two buyers can never
both take the last available use. A reservation stops counting when it
expires or its payment stops being pending, so an abandoned checkout
can't hold a use forever.
"""
import csv
import io
import re
from datetime import datetime, timedelta, timezone

from flask import current_app

from app.extensions import db
from app.models.discounts import (
    DISCOUNT_CURRENCIES, DISCOUNT_KINDS, TARGET_TYPES, DiscountCode, DiscountCodeAccount, DiscountCodeTarget,
    DiscountRedemption,
)
from app.models.resource import ResourcePayment, ResourcePurchase
from app.services.audit import log_action
from app.services.money import format_money
from app.utils.responses import ApiError

CODE_RE = re.compile(r"^[A-Z0-9][A-Z0-9_-]{2,39}$")
BPS_TOTAL = 10_000
DEFAULT_RESERVATION_MINUTES = 30
FIELDS = {"code", "label", "status", "kind", "percentBps", "fixedAmounts", "currencies", "scope", "targets",
          "startsAt", "endsAt", "maxRedemptions", "maxPerCustomer", "minPurchase", "firstPurchaseOnly",
          "restrictedToAccounts", "accountEmails", "refundRestoresUse"}


def _now():
    return datetime.now(timezone.utc)


def _reservation_minutes():
    value = current_app.config.get("DISCOUNT_RESERVATION_MINUTES", DEFAULT_RESERVATION_MINUTES)
    return value if isinstance(value, int) and 5 <= value <= 24 * 60 else DEFAULT_RESERVATION_MINUTES


def normalize_code(raw):
    text = (raw or "").strip().upper() if isinstance(raw, str) else ""
    return text if CODE_RE.match(text) else None


def _refuse(message, error_code, status=422, **errors):
    raise ApiError(message, status, code=error_code, errors=errors or None)


# --- administration -----------------------------------------------------------------------------

def _err(message, **fields):
    _refuse(message, "validation_error", **{k: v if isinstance(v, list) else [v] for k, v in fields.items()})


def _pos_int(value, field, allow_none=True):
    if value is None and allow_none:
        return None
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        _err(f"{field} must be a whole number above zero.", **{field: "Invalid."})
    return value


def _money_map(value, field, allow_zero=False):
    if value in (None, {}):
        return None
    if not isinstance(value, dict):
        _err(f"{field} must map KES/USD to minor units.", **{field: "Invalid."})
    out = {}
    for cur, amount in value.items():
        cur = str(cur).upper()
        if cur not in DISCOUNT_CURRENCIES:
            _err("Discounts use KES or USD.", **{field: f"Unsupported currency {cur}."})
        if not isinstance(amount, int) or isinstance(amount, bool) or amount < 0 or (amount == 0 and not allow_zero):
            _err(f"{field} amounts are whole minor units{' (0 or more)' if allow_zero else ' above zero'}.",
                 **{field: f"{cur}: invalid amount."})
        out[cur] = amount
    return out or None


def _when(value, field):
    if value in (None, ""):
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        _err(f"{field} must be a date and time.", **{field: "Invalid date."})
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _target_problem(target_type, target_id):
    from app.models.bundles import CourseBundle
    from app.models.learning import LearningProgram
    from app.models.resource import Resource

    if target_type == "resource":
        row = db.session.get(Resource, target_id)
        if row is None:
            return "Resource not found."
        return None if row.access_type == "premium" else "Only premium resources are sold."
    if target_type == "course":
        row = db.session.get(LearningProgram, target_id)
        if row is None:
            return "Course not found."
        if row.provider_organization_id is not None:
            return "Partner courses can't be discounted until a partner promotion rule is approved (O32)."
        return None if row.access_type == "product" else "Only courses sold on their own can be discounted."
    if target_type == "bundle":
        return None if db.session.get(CourseBundle, target_id) is not None else "Bundle not found."
    return "Unknown target type."


def _apply_fields(code, raw, actor, has_redemptions):
    from app.models.user import User

    unknown = set(raw) - FIELDS
    if unknown:
        _err(f"Unknown fields: {', '.join(sorted(unknown))}.", fields=sorted(unknown))
    if "code" in raw:
        value = normalize_code(raw["code"])
        if value is None:
            _err("Codes are 3-40 letters, digits, '-' or '_'.", code="Invalid code.")
        if has_redemptions and value != code.code:
            _refuse("A code that has been used can't be renamed. Create a new code instead.", "code_in_use", 409)
        clash = DiscountCode.query.filter(DiscountCode.code == value, DiscountCode.id != (code.id or 0)).first()
        if clash:
            _refuse("That code already exists.", "code_exists", 409)
        code.code = value
    if "label" in raw:
        label = (raw["label"] or "").strip() if isinstance(raw["label"], str) else ""
        if not label:
            _err("Give the code an internal name.", label="Required.")
        code.label = label[:200]
    if "status" in raw:
        if raw["status"] not in ("enabled", "disabled"):
            _err("Status is enabled or disabled.", status="Invalid.")
        code.status = raw["status"]
    if "kind" in raw:
        if raw["kind"] not in DISCOUNT_KINDS:
            _err("Kind is percentage or fixed.", kind="Invalid.")
        code.kind = raw["kind"]
    if "percentBps" in raw:
        value = raw["percentBps"]
        if value is not None and (not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= 9999):
            _err("A percentage is 0.01% to 99.99% (1-9999 basis points).", percentBps="Out of range.")
        code.percent_bps = value
    if "fixedAmounts" in raw:
        code.fixed_amounts = _money_map(raw["fixedAmounts"], "fixedAmounts")
    if "currencies" in raw:
        value = raw["currencies"]
        if value in (None, []):
            code.currencies = None
        elif not isinstance(value, list) or not set(value) <= set(DISCOUNT_CURRENCIES):
            _err("Currencies are KES and/or USD.", currencies="Invalid.")
        else:
            code.currencies = sorted(set(value))
    if "scope" in raw:
        if raw["scope"] not in ("all", "selected"):
            _err("Scope is all or selected.", scope="Invalid.")
        code.scope = raw["scope"]
    if "startsAt" in raw:
        code.starts_at = _when(raw["startsAt"], "startsAt")
    if "endsAt" in raw:
        code.ends_at = _when(raw["endsAt"], "endsAt")
    if "maxRedemptions" in raw:
        code.max_redemptions = _pos_int(raw["maxRedemptions"], "maxRedemptions")
    if "maxPerCustomer" in raw:
        code.max_per_customer = _pos_int(raw["maxPerCustomer"], "maxPerCustomer")
    if "minPurchase" in raw:
        code.min_purchase = _money_map(raw["minPurchase"], "minPurchase", allow_zero=True)
    for field, attr in (("firstPurchaseOnly", "first_purchase_only"), ("restrictedToAccounts", "restricted_to_accounts"),
                        ("refundRestoresUse", "refund_restores_use")):
        if field in raw:
            if not isinstance(raw[field], bool):
                _err(f"{field} is true or false.", **{field: "Invalid."})
            setattr(code, attr, raw[field])

    # Cross-field checks.
    if code.kind == "percentage":
        if code.percent_bps is None:
            _err("Give the percentage.", percentBps="Required.")
        code.fixed_amounts = None
    elif code.kind == "fixed":
        if not code.fixed_amounts:
            _err("A fixed discount needs an amount in each currency it applies to.", fixedAmounts="Required.")
        code.percent_bps = None
    else:
        _err("Choose percentage or fixed.", kind="Required.")
    if code.starts_at and code.ends_at and code.ends_at <= code.starts_at:
        _err("The end must be after the start.", endsAt="Must be after the start.")

    if "targets" in raw:
        targets = raw["targets"] if isinstance(raw["targets"], list) else None
        if targets is None:
            _err("Targets must be a list.", targets="Invalid.")
        seen, problems = set(), {}
        for item in targets:
            t_type = item.get("type") if isinstance(item, dict) else None
            t_id = item.get("id") if isinstance(item, dict) else None
            if t_type not in TARGET_TYPES or not isinstance(t_id, int) or isinstance(t_id, bool):
                _err("Each target is {type: resource|course|bundle, id}.", targets="Invalid target.")
            problem = _target_problem(t_type, t_id)
            if problem:
                problems[f"{t_type}:{t_id}"] = [problem]
            seen.add((t_type, t_id))
        if problems:
            raise ApiError("Some items can't be discounted.", 422, code="target_not_eligible",
                           errors={"targets": problems})
        code.targets = [DiscountCodeTarget(target_type=t, target_id=i) for t, i in sorted(seen)]
    if code.scope == "selected" and not code.targets:
        _err("Choose the items this code applies to, or set the scope to all.", targets="Required.")

    if "accountEmails" in raw:
        emails = raw["accountEmails"] if isinstance(raw["accountEmails"], list) else None
        if emails is None:
            _err("accountEmails must be a list.", accountEmails="Invalid.")
        wanted = sorted({str(e).strip().lower() for e in emails if str(e).strip()})
        users = User.query.filter(db.func.lower(User.email).in_(wanted)).all() if wanted else []
        missing = sorted(set(wanted) - {u.email.lower() for u in users})
        if missing:
            _err("Some email addresses don't belong to a WSF account.", accountEmails=[f"No account: {m}" for m in missing])
        code.accounts = [DiscountCodeAccount(user_id=u.id) for u in users]
    if code.restricted_to_accounts and not code.accounts:
        _err("Add the accounts this code is for, or turn off the account restriction.", accountEmails="Required.")


def _has_redemptions(code):
    return code.id is not None and DiscountRedemption.query.filter_by(discount_code_id=code.id).first() is not None


def create_code(raw, actor):
    if not isinstance(raw, dict):
        _err("Send an object.", body="Invalid.")
    raw = dict(raw)
    raw.pop("expectedUpdatedAt", None)
    code = DiscountCode(created_by_id=getattr(actor, "id", None), status="disabled", scope="selected")
    for required in ("code", "label", "kind"):
        if required not in raw:
            _err(f"{required} is required.", **{required: "Required."})
    _apply_fields(code, raw, actor, False)
    db.session.add(code)
    db.session.commit()
    log_action(actor, "discount_code.created", "DiscountCode", code.id,
               changes={"code": code.code, "status": code.status})
    return code


def update_code(code_id, raw, actor):
    from app.services.edit_conflicts import check_version, pop_expected_version

    if not isinstance(raw, dict):
        _err("Send an object.", body="Invalid.")
    raw = dict(raw)
    expected = pop_expected_version(raw)
    code = DiscountCode.query.with_for_update().filter_by(id=code_id).one_or_none()
    if code is None:
        _refuse("Discount code not found.", "not_found", 404)
    check_version(code, expected, "This discount code")
    _apply_fields(code, raw, actor, _has_redemptions(code))
    code.updated_at = _now()
    db.session.commit()
    log_action(actor, "discount_code.updated", "DiscountCode", code.id,
               changes={"fields": sorted(raw), "status": code.status})
    return code


# --- eligibility and pricing ---------------------------------------------------------------------

def _active_filter(now):
    """Redemptions that use up a code right now."""
    return db.or_(
        DiscountRedemption.status == "redeemed",
        db.and_(DiscountRedemption.status == "refunded", ~DiscountCode.refund_restores_use),
        db.and_(DiscountRedemption.status == "reserved", DiscountRedemption.reserved_until > now,
                ResourcePayment.status == "pending"),
    )


def uses(code, user_id=None, now=None):
    q = (DiscountRedemption.query.join(DiscountCode, DiscountCode.id == DiscountRedemption.discount_code_id)
         .join(ResourcePayment, ResourcePayment.id == DiscountRedemption.resource_payment_id)
         .filter(DiscountRedemption.discount_code_id == code.id, _active_filter(now or _now())))
    if user_id is not None:
        q = q.filter(DiscountRedemption.user_id == user_id)
    return q.count()


def target_for(item):
    """(target_type, id, partner?) for a Resource, LearningProgram or CourseBundle."""
    from app.models.bundles import CourseBundle
    from app.models.learning import LearningProgram

    if isinstance(item, CourseBundle):
        return "bundle", item.id, False
    if isinstance(item, LearningProgram):
        return "course", item.id, item.provider_organization_id is not None
    return "resource", item.id, False


def _first_purchase(user):
    return ResourcePurchase.query.filter_by(user_id=user.id).first() is None


def evaluate(code, *, user, item, currency, list_minor, now=None):
    """Discount in minor units for this buyer and item, or ApiError (422)
    saying why not. Counts are only exact while the caller holds the code
    row lock (apply_to_payment does)."""
    from app.services.commerce_activation import is_enabled

    now = now or _now()
    if not is_enabled("discountCodes"):
        _refuse("Discount codes aren't available right now.", "discounts_disabled")
    if code is None or code.status != "enabled":
        _refuse("This code isn't valid.", "discount_invalid")
    if code.starts_at and now < code.starts_at:
        _refuse("This code isn't active yet.", "discount_not_started")
    if code.ends_at and now >= code.ends_at:
        _refuse("This code has expired.", "discount_expired")
    # Batch D6b: a code linked to a sponsorship works only while one of its
    # sponsorships is live (and sponsoredDiscounts is on).
    from app.services.sponsorships import sponsored_code_refusal

    refusal = sponsored_code_refusal(code, now.date())
    if refusal:
        _refuse(*refusal)
    target_type, target_id, partner = target_for(item)
    if partner:
        # Blocked in code: no approved rule for who bears a partner discount.
        _refuse("Discount codes can't be used on partner courses.", "discount_not_eligible")
    if code.scope == "selected" and not any(t.target_type == target_type and t.target_id == target_id
                                            for t in code.targets):
        _refuse("This code can't be used for this item.", "discount_not_eligible")
    if currency not in DISCOUNT_CURRENCIES or (code.currencies and currency not in code.currencies):
        _refuse(f"This code can't be used for payments in {currency}.", "discount_currency")
    if code.kind == "fixed" and currency not in (code.fixed_amounts or {}):
        _refuse(f"This code has no {currency} amount.", "discount_currency")
    minimum = (code.min_purchase or {}).get(currency)
    if minimum is not None and list_minor < minimum:
        _refuse(f"This code needs a purchase of at least {format_money(minimum, currency)}.", "discount_minimum")
    if code.requires_account and user is None:
        _refuse("Sign in to use this code.", "discount_account_required")
    if code.restricted_to_accounts and not any(a.user_id == user.id for a in code.accounts):
        _refuse("This code isn't available for your account.", "discount_not_eligible")
    if code.first_purchase_only and not _first_purchase(user):
        _refuse("This code is for a first purchase only.", "discount_first_purchase")
    if code.max_redemptions is not None and uses(code, now=now) >= code.max_redemptions:
        _refuse("This code has reached its limit.", "discount_limit_reached")
    if code.max_per_customer is not None and uses(code, user_id=user.id, now=now) >= code.max_per_customer:
        _refuse("You've already used this code the maximum number of times.", "discount_customer_limit")

    if code.kind == "percentage":
        # Integer arithmetic only; the discount is rounded DOWN to the
        # currency's minor unit, so the buyer never pays less than the rule.
        discount = list_minor * code.percent_bps // BPS_TOTAL
    else:
        discount = code.fixed_amounts[currency]
    if discount <= 0:
        _refuse("This code gives no discount on this item.", "discount_not_eligible")
    if discount >= list_minor:
        # No zero-total or negative orders through Paystack (DISCOUNT_CODES.md).
        _refuse("This code would make the order free, which online checkout doesn't support.", "discount_exceeds_price")
    return discount


def _lookup(raw_code, lock=False):
    value = normalize_code(raw_code)
    if value is None:
        _refuse("This code isn't valid.", "discount_invalid")
    q = DiscountCode.query.filter_by(code=value)
    if lock:
        q = q.with_for_update().populate_existing()
    return q.one_or_none()


def quote(raw_code, *, user, item, currency, list_minor):
    """Preview for the checkout form. Advisory only: checkout re-applies
    the code under lock, and only that result is charged."""
    code = _lookup(raw_code)
    discount = evaluate(code, user=user, item=item, currency=currency, list_minor=list_minor)
    return {
        "code": code.code, "currency": currency,
        "originalMinor": list_minor, "discountMinor": discount, "payableMinor": list_minor - discount,
        "originalFormatted": format_money(list_minor, currency),
        "discountFormatted": format_money(discount, currency),
        "payableFormatted": format_money(list_minor - discount, currency),
    }


def apply_to_payment(payment, raw_code, *, user, item):
    """Called by every checkout start after the payment row is flushed and
    BEFORE Paystack is initialized. Locks the code row until the caller
    commits, re-validates, reduces payment.amount_subunits, freezes the
    snapshot and reserves one use."""
    code = _lookup(raw_code, lock=True)
    now = _now()
    list_minor = payment.amount_subunits
    discount = evaluate(code, user=user, item=item, currency=payment.currency, list_minor=list_minor, now=now)
    payable = list_minor - discount
    payment.amount_subunits = payable
    payment.discount_snapshot = {
        "codeId": code.id, "code": code.code, "label": code.label, "kind": code.kind,
        "percentBps": code.percent_bps, "fixedMinor": (code.fixed_amounts or {}).get(payment.currency),
        "currency": payment.currency, "listMinor": list_minor, "discountMinor": discount, "payableMinor": payable,
        "refundRestoresUse": code.refund_restores_use, "appliedAt": now.isoformat(),
    }
    db.session.add(DiscountRedemption(
        discount_code_id=code.id, resource_payment_id=payment.id, user_id=getattr(user, "id", None),
        status="reserved", currency=payment.currency, list_minor=list_minor, discount_minor=discount,
        charged_minor=payable, reserved_until=now + timedelta(minutes=_reservation_minutes())))
    db.session.flush()
    return payment.discount_snapshot


# --- lifecycle -----------------------------------------------------------------------------------

def _redemption(payment):
    if payment is None or not payment.discount_snapshot:
        return None
    return DiscountRedemption.query.filter_by(resource_payment_id=payment.id).with_for_update().one_or_none()


def release_for_payment(payment, reason):
    """Initialization failed, payment failed/abandoned, or cancelled. The
    caller commits."""
    row = _redemption(payment)
    if row is not None and row.status == "reserved":
        row.status, row.release_reason, row.released_at = "released", reason[:40], _now()


def redeem_for_payment(payment):
    """Inside consume's locked transaction. Idempotent. A payment verified
    after its reservation expired is still honoured (the customer paid the
    discounted amount) and flagged; it may take a code past its limit by
    the late payments only, which the report shows."""
    row = _redemption(payment)
    if row is None or row.status in ("redeemed", "refunded"):
        return row
    now = _now()
    row.redeemed_late = row.status == "released" or row.reserved_until <= now
    row.status, row.redeemed_at = "redeemed", now
    return row


def refund_for_purchase(purchase):
    """A full refund was recorded. The use comes back only if the code's
    approved policy says so (refund_restores_use); never silently."""
    payment = ResourcePayment.query.filter_by(purchase_id=purchase.id).order_by(ResourcePayment.id.desc()).first()
    row = _redemption(payment)
    if row is not None and row.status == "redeemed":
        row.status, row.refunded_at = "refunded", _now()
    return row


def release_expired(now=None):
    """Housekeeping (flask discounts-release-expired). Marks reservations
    that no longer count as released. Counting never depended on this."""
    now = now or _now()
    rows = (DiscountRedemption.query.join(ResourcePayment, ResourcePayment.id == DiscountRedemption.resource_payment_id)
            .filter(DiscountRedemption.status == "reserved",
                    db.or_(DiscountRedemption.reserved_until <= now, ResourcePayment.status != "pending"))
            .with_for_update(of=DiscountRedemption).all())
    for row in rows:
        row.status, row.released_at = "released", now
        row.release_reason = "expired" if row.payment.status == "pending" else f"payment_{row.payment.status}"[:40]
    db.session.commit()
    return len(rows)


# --- reporting -----------------------------------------------------------------------------------

def effective_status(row, now=None):
    if row.status != "reserved":
        return row.status
    if row.payment is not None and row.payment.status != "pending":
        return "released" if row.payment.status in ("failed", "abandoned") else row.status
    return "expired" if row.reserved_until <= (now or _now()) else "reserved"


def code_payload(code, *, stats=True):
    body = {
        "id": code.id, "code": code.code, "label": code.label, "status": code.status, "kind": code.kind,
        "percentBps": code.percent_bps, "fixedAmounts": code.fixed_amounts or {}, "currencies": code.currencies,
        "scope": code.scope, "targets": [{"type": t.target_type, "id": t.target_id} for t in code.targets],
        "startsAt": code.starts_at.isoformat() if code.starts_at else None,
        "endsAt": code.ends_at.isoformat() if code.ends_at else None,
        "maxRedemptions": code.max_redemptions, "maxPerCustomer": code.max_per_customer,
        "minPurchase": code.min_purchase or {}, "firstPurchaseOnly": code.first_purchase_only,
        "restrictedToAccounts": code.restricted_to_accounts, "accountCount": len(code.accounts),
        "refundRestoresUse": code.refund_restores_use, "requiresAccount": code.requires_account,
        "updatedAt": code.updated_at.isoformat() if code.updated_at else None,
    }
    if stats:
        body["totals"] = totals(code)
    return body


def totals(code):
    now = _now()
    out = {"used": uses(code, now=now), "byStatus": {}, "byCurrency": {}}
    for row in DiscountRedemption.query.filter_by(discount_code_id=code.id).all():
        status = effective_status(row, now)
        out["byStatus"][status] = out["byStatus"].get(status, 0) + 1
        if status == "redeemed":
            cur = out["byCurrency"].setdefault(row.currency, {"sales": 0, "listMinor": 0, "discountMinor": 0,
                                                              "chargedMinor": 0})
            cur["sales"] += 1
            cur["listMinor"] += row.list_minor
            cur["discountMinor"] += row.discount_minor
            cur["chargedMinor"] += row.charged_minor
    for cur, row in out["byCurrency"].items():  # never summed across currencies
        row["discountFormatted"] = format_money(row["discountMinor"], cur)
        row["chargedFormatted"] = format_money(row["chargedMinor"], cur)
    return out


def redemption_rows(code):
    now = _now()
    rows = (DiscountRedemption.query.filter_by(discount_code_id=code.id)
            .order_by(DiscountRedemption.created_at.desc(), DiscountRedemption.id.desc()).all())
    return [{
        "reference": r.payment.reference if r.payment else None, "status": effective_status(r, now),
        "releaseReason": r.release_reason, "late": r.redeemed_late, "userId": r.user_id, "currency": r.currency,
        "listMinor": r.list_minor, "discountMinor": r.discount_minor, "chargedMinor": r.charged_minor,
        "discountFormatted": format_money(r.discount_minor, r.currency),
        "chargedFormatted": format_money(r.charged_minor, r.currency),
        "item": (r.payment.discount_snapshot or {}).get("code") and _item_label(r.payment),
        "createdAt": r.created_at.isoformat() if r.created_at else None,
        "redeemedAt": r.redeemed_at.isoformat() if r.redeemed_at else None,
        "reservedUntil": r.reserved_until.isoformat() if r.reserved_until else None,
    } for r in rows]


def _item_label(payment):
    item = payment.item
    if payment.course_bundle_id is not None:
        return (payment.bundle_snapshot or {}).get("name") or getattr(item, "name", None)
    return getattr(item, "title", None) or getattr(item, "name", None)


def _safe_cell(value):
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def redemptions_csv(code):
    """Per-sale export with no customer names or emails (payment reference
    only). Amounts in each row's own currency, minor units."""
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["Code", "Payment reference", "Item", "Status", "Currency", "List (minor)", "Discount (minor)",
                     "Charged (minor)", "Reserved at", "Redeemed at", "Late"])
    for row in redemption_rows(code):
        writer.writerow([_safe_cell(code.code), _safe_cell(row["reference"]), _safe_cell(row["item"]),
                         row["status"], row["currency"], row["listMinor"], row["discountMinor"], row["chargedMinor"],
                         row["createdAt"] or "", row["redeemedAt"] or "", "yes" if row["late"] else ""])
    return out.getvalue()


def snapshot_summary(payment):
    """What receipts, the account and Studio show for a discounted payment."""
    snap = getattr(payment, "discount_snapshot", None) if payment is not None else None
    if not snap:
        return None
    cur = snap["currency"]
    return {"code": snap["code"], "currency": cur, "originalMinor": snap["listMinor"],
            "discountMinor": snap["discountMinor"], "payableMinor": snap["payableMinor"],
            "originalFormatted": format_money(snap["listMinor"], cur),
            "discountFormatted": format_money(snap["discountMinor"], cur),
            "payableFormatted": format_money(snap["payableMinor"], cur)}
