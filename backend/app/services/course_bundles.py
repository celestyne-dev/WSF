"""Batch D4: course bundles (see app/models/bundles.py and COURSE_BUNDLES.md).

Eligibility (D4.3). A programme can be in a bundle only when it is:
* WSF-owned (no provider organization). Partner programmes are refused
  (`partner_bundle_disabled`) until the owner approves how one bundle
  payment is split between providers. Nothing here invents that split.
* sold as a paid product (access type "product"), not external, and not
  archived. A draft programme may be configured, but the bundle can't be
  bought until every programme is published.

Prices are per currency (KES / USD) in integer minor units and are the
only amounts checkout uses. There is no conversion, no proration and no
discount for programmes the buyer already has. A buyer who already has
some of the programmes is told which, and must confirm before paying. A
buyer who already has all of them can't buy the bundle.
"""
from datetime import datetime, timezone

from app.extensions import db
from app.models.bundles import (BUNDLE_CHECKOUT_MODES, BUNDLE_CURRENCIES, BundleGrant, CourseBundle,
                                CourseBundlePrice, CourseBundleProgram)
from app.models.learning import LearningProgram
from app.models.resource import ResourcePurchase
from app.services.audit import log_action
from app.utils.responses import ApiError

MIN_PROGRAMS = 2
MAX_PROGRAMS = 20
PARTNER_BUNDLE_DISABLED = ("Partner programmes can't be bundled yet: how a bundle payment is shared between "
                           "providers hasn't been approved.")


def _err(message, status=422, code="validation_error", **details):
    raise ApiError(message, status, code=code, errors=details or None)


def _now():
    return datetime.now(timezone.utc)


# --- eligibility ---------------------------------------------------------------------------------

def program_ineligibility(program):
    """None if the programme may be configured into a bundle, else why."""
    if program.provider_organization_id is not None or program.review_status is not None:
        return PARTNER_BUNDLE_DISABLED
    if program.access_type != "product":
        return "Only paid (Product access) programmes can be bundled."
    if program.status == "archived":
        return "Archived programmes can't be bundled."
    return None


def bundle_for_product(product):
    return CourseBundle.query.filter_by(product_id=product.id).first() if product and product.id else None


def bundle_programs(bundle):
    return [row.learning_program for row in bundle.programs]


def bundle_ineligibility(bundle, now=None):
    """None if the bundle can be bought right now, else why (customer-safe)."""
    product = bundle.product
    now = now or _now()
    if product is None or product.purchase_destination != "bundle" or product.status != "active" \
            or not product.is_active:
        return "This bundle isn't on sale."
    # Batch D activation switch (off on deploy). A payment already started
    # still completes: consume grants from its snapshot, not from this check.
    from app.services.commerce_activation import is_enabled

    if not is_enabled("bundles"):
        return "This bundle isn't on sale."
    if bundle.available_from and now < bundle.available_from:
        return "This bundle isn't on sale yet."
    if bundle.available_until and now >= bundle.available_until:
        return "This bundle is no longer on sale."
    programs = bundle_programs(bundle)
    if len(programs) < MIN_PROGRAMS:
        return "This bundle isn't on sale."
    for program in programs:
        if program_ineligibility(program) or program.status != "published":
            return "A course in this bundle isn't available right now."
    if not bundle.prices:
        return "This bundle isn't on sale."
    return None


def bundle_price(bundle, currency=None):
    prices = {p.currency: p.amount_minor for p in bundle.prices}
    if currency:
        currency = currency.strip().upper()
        if currency not in prices:
            raise ApiError("This bundle isn't available in that currency.", 422, code="currency_not_available")
        return currency, prices[currency]
    if len(prices) != 1:
        raise ApiError("Choose a currency.", 422, code="currency_required", errors={"currency": sorted(prices)})
    (currency, amount), = prices.items()
    return currency, amount


def snapshot(bundle):
    """What a buyer is sold, fixed when checkout starts."""
    return {"bundleId": bundle.id, "name": bundle.name, "productSlug": bundle.slug,
            "programs": [{"id": row.learning_program_id, "title": row.learning_program.title,
                          "slug": row.learning_program.slug, "position": i}
                         for i, row in enumerate(bundle.programs)],
            "accessTerms": bundle.access_terms, "disclosures": bundle.disclosures}


# --- administration (D4.2) -----------------------------------------------------------------------

def _int_list(value):
    if not isinstance(value, list) or not all(isinstance(v, int) and not isinstance(v, bool) and v > 0
                                              for v in value):
        _err("programIds must be a list of programme ids.", programIds=["Expected programme ids."])
    return value


def _parse_when(raw, field):
    if raw in (None, ""):
        return None
    try:
        value = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        _err(f"{field} must be a date and time.", **{field: ["Invalid date."]})
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def configure(product, raw, actor):
    """Create or replace a product's bundle configuration. `raw` keys:
    programIds (ordered), prices {KES: minor, USD: minor}, accessTerms,
    disclosures, checkoutMode, availableFrom, availableUntil.

    Changing the contents only affects purchases started afterwards; every
    earlier purchase keeps its own grants."""
    from app.services.edit_conflicts import check_version, pop_expected_version

    raw = dict(raw) if isinstance(raw, dict) else {}
    expected = pop_expected_version(raw)
    unknown = set(raw) - {"programIds", "prices", "accessTerms", "disclosures", "checkoutMode", "availableFrom",
                          "availableUntil"}
    if unknown:
        _err(f"Unknown fields: {', '.join(sorted(unknown))}.", fields=sorted(unknown))
    ids = _int_list(raw.get("programIds"))
    if len(ids) != len(set(ids)):
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        _err("A programme can be in a bundle only once.", programIds=[f"Duplicate programme {i}." for i in dupes])
    if not MIN_PROGRAMS <= len(ids) <= MAX_PROGRAMS:
        _err(f"A bundle needs {MIN_PROGRAMS} to {MAX_PROGRAMS} programmes.", programIds=["Wrong number."])
    found = {p.id: p for p in LearningProgram.query.filter(LearningProgram.id.in_(ids)).all()}
    problems = {}
    for pid in ids:
        program = found.get(pid)
        reason = "Programme not found." if program is None else program_ineligibility(program)
        if reason:
            problems[str(pid)] = [reason]
    if problems:
        code = "partner_bundle_disabled" if any(PARTNER_BUNDLE_DISABLED in v for v in problems.values()) \
            else "program_not_eligible"
        raise ApiError("Some programmes can't be in this bundle.", 422, code=code, errors={"programs": problems})

    prices = raw.get("prices")
    if not isinstance(prices, dict) or not prices:
        _err("Give at least one price.", prices=["Required."])
    clean_prices = {}
    for currency, amount in prices.items():
        cur = str(currency).upper()
        if cur not in BUNDLE_CURRENCIES:
            _err("Bundles are priced in KES or USD.", prices=[f"Unsupported currency {currency}."])
        if not isinstance(amount, int) or isinstance(amount, bool) or amount <= 0:
            _err("Prices are whole numbers of minor units above zero.", prices=[f"{cur}: invalid amount."])
        clean_prices[cur] = amount
    mode = raw.get("checkoutMode") or "account"
    if mode not in BUNDLE_CHECKOUT_MODES:
        _err("Checkout mode must be 'account' or 'purchase_first'.", checkoutMode=["Invalid."])
    start = _parse_when(raw.get("availableFrom"), "availableFrom")
    end = _parse_when(raw.get("availableUntil"), "availableUntil")
    if start and end and end <= start:
        _err("The end of availability must be after its start.", availableUntil=["Must be after the start."])

    bundle = CourseBundle.query.with_for_update().filter_by(product_id=product.id).one_or_none()
    if bundle is None:
        bundle = CourseBundle(product_id=product.id)
        db.session.add(bundle)
        db.session.flush()
    else:
        check_version(bundle, expected, "This bundle")
    before = [row.learning_program_id for row in bundle.programs]
    CourseBundleProgram.query.filter_by(bundle_id=bundle.id).delete(synchronize_session=False)
    CourseBundlePrice.query.filter_by(bundle_id=bundle.id).delete(synchronize_session=False)
    db.session.flush()
    for position, pid in enumerate(ids):
        db.session.add(CourseBundleProgram(bundle_id=bundle.id, learning_program_id=pid, position=position))
    for cur, amount in sorted(clean_prices.items()):
        db.session.add(CourseBundlePrice(bundle_id=bundle.id, currency=cur, amount_minor=amount))
    bundle.access_terms = (raw.get("accessTerms") or "").strip()[:5000] or None
    bundle.disclosures = (raw.get("disclosures") or "").strip()[:5000] or None
    bundle.checkout_mode = mode
    bundle.available_from, bundle.available_until = start, end
    bundle.updated_at = _now()
    db.session.commit()
    db.session.expire(bundle)
    log_action(actor, "course_bundle.configured", "Product", product.id,
               changes={"programIds": {"before": before, "after": ids}, "prices": clean_prices,
                        "checkoutMode": mode})
    return bundle


# --- ownership and entitlement -------------------------------------------------------------------

def has_bundle_grant(user, program):
    """An ACTIVE bundle purchase owned by `user` that granted `program`."""
    if user is None:
        return False
    return db.session.query(BundleGrant.id).join(ResourcePurchase, ResourcePurchase.id == BundleGrant.purchase_id) \
        .filter(BundleGrant.learning_program_id == program.id, ResourcePurchase.user_id == user.id,
                ResourcePurchase.status == "active").first() is not None


def access_sources(user, program):
    """Why `user` can open a paid programme: a list of {kind, label}. For
    display only (access itself is decided by can_access_program_content)."""
    from app.services.learning_access import lifetime_unlocks_program

    if user is None:
        return []
    out = []
    if ResourcePurchase.query.filter_by(user_id=user.id, learning_program_id=program.id, status="active").first():
        out.append({"kind": "purchase", "label": "Bought on its own"})
    rows = db.session.query(BundleGrant, ResourcePurchase).join(
        ResourcePurchase, ResourcePurchase.id == BundleGrant.purchase_id).filter(
        BundleGrant.learning_program_id == program.id, ResourcePurchase.user_id == user.id,
        ResourcePurchase.status == "active").all()
    for _, purchase in rows:
        name = (purchase.course_bundle.name if purchase.course_bundle else None) or "a bundle"
        out.append({"kind": "bundle", "label": f"Included in {name}", "orderNumber": purchase.order_number})
    if lifetime_unlocks_program(program, user):
        out.append({"kind": "lifetime", "label": "Included with WSF Lifetime"})
    return out


def owned_programs(user, programs):
    """Programmes in `programs` the user can already open (any source)."""
    from app.services.learning_access import can_access_program_content

    if user is None:
        return []
    return [p for p in programs if can_access_program_content(p, user)]


def grants_for(purchase):
    return BundleGrant.query.filter_by(purchase_id=purchase.id).order_by(BundleGrant.position).all()


def create_grants(purchase, payment):
    """Write the purchase's grants from the payment's checkout-time snapshot,
    once. Called inside the locked consume transaction; a replay finds them."""
    if grants_for(purchase):
        return
    for item in (payment.bundle_snapshot or {}).get("programs", []):
        db.session.add(BundleGrant(purchase_id=purchase.id, learning_program_id=item["id"],
                                   title=(item.get("title") or "")[:200] or "Course", position=item.get("position", 0)))
    db.session.flush()


def after_bundle_purchase(purchase):
    """Enrol the owner in every granted programme. An existing enrolment
    (and its progress) is kept or reactivated, never duplicated."""
    from app.services.learning_enrollments import enroll

    if purchase.user_id is None or purchase.status != "active":
        return
    for grant in grants_for(purchase):
        program = grant.learning_program
        if program is None or program.status != "published":
            continue
        try:
            enroll(program, purchase.user)
        except ApiError:
            db.session.rollback()


# --- payloads ------------------------------------------------------------------------------------

def _program_row(program, viewer=None):
    from app.services.learning_certificates import program_issues_certificates

    row = {"id": program.id, "title": program.title, "slug": program.slug,
           "available": program.status == "published",
           "certificate": bool(program_issues_certificates(program))}
    if viewer is not None:
        row["viewerHasAccess"] = bool(owned_programs(viewer, [program]))
    return row


def public_payload(bundle, viewer=None):
    """What the Shop product page needs. None if the bundle isn't on sale."""
    from app.services.money import format_money
    from app.services.payment_providers import TRANSACTION_RESOURCE_PURCHASE
    from app.services.payment_settings import available_checkout_currencies, get_payment_settings

    if bundle is None or bundle_ineligibility(bundle) is not None:
        return None
    currencies = [p.currency for p in bundle.prices]
    available = set(available_checkout_currencies(currencies, TRANSACTION_RESOURCE_PURCHASE, get_payment_settings()))
    programs = [_program_row(p, viewer) for p in bundle_programs(bundle)]
    owns_bundle = bool(viewer and ResourcePurchase.query.filter_by(user_id=viewer.id, course_bundle_id=bundle.id,
                                                                   status="active").first())
    return {
        "destination": "bundle", "targetSlug": bundle.slug, "checkoutMode": bundle.checkout_mode,
        "guestCheckout": bundle.checkout_mode == "purchase_first",
        "prices": [{"currency": p.currency, "amountMinor": p.amount_minor,
                    "formatted": format_money(p.amount_minor, p.currency),
                    "checkoutAvailable": p.currency in available} for p in bundle.prices],
        "checkoutAvailable": bool(available),
        "programs": programs, "accessTerms": bundle.access_terms, "disclosures": bundle.disclosures,
        "viewerOwnsBundle": owns_bundle,
        "viewerOwnsAll": bool(viewer) and all(r.get("viewerHasAccess") for r in programs),
        "notes": ["A bundle gives access to each course listed. It isn't a learning path and doesn't add a "
                  "certificate of its own; each course keeps its own certificate rules."],
    }


def _admin_problem(bundle):
    from app.services.commerce_activation import is_enabled

    if not is_enabled("bundles"):
        return "Bundle checkout is switched off (commerce activation flag 'bundles')."
    return bundle_ineligibility(bundle)


def admin_payload(product):
    bundle = bundle_for_product(product)
    if bundle is None:
        return {"configured": False, "programs": [], "prices": {}, "checkoutMode": "account"}
    sold = ResourcePurchase.query.filter_by(course_bundle_id=bundle.id).count()
    return {
        "configured": True, "id": bundle.id,
        "programs": [{**_program_row(row.learning_program), "position": row.position,
                      "problem": program_ineligibility(row.learning_program)} for row in bundle.programs],
        "prices": {p.currency: p.amount_minor for p in bundle.prices},
        "accessTerms": bundle.access_terms, "disclosures": bundle.disclosures, "checkoutMode": bundle.checkout_mode,
        "availableFrom": bundle.available_from.isoformat() if bundle.available_from else None,
        "availableUntil": bundle.available_until.isoformat() if bundle.available_until else None,
        "onSaleProblem": _admin_problem(bundle), "purchaseCount": sold,
        "updatedAt": bundle.updated_at.isoformat() if bundle.updated_at else None,
    }


def purchase_programs(purchase):
    """The programmes a bundle purchase granted (as sold), with their
    current availability and certificate eligibility."""
    from app.services.learning_certificates import program_issues_certificates

    out = []
    for grant in grants_for(purchase):
        program = grant.learning_program
        out.append({"id": grant.learning_program_id, "title": grant.title,
                    "slug": program.slug if program else None,
                    "courseUrl": f"/learning/{program.slug}" if program and program.status == "published" else None,
                    "available": bool(program and program.status == "published"),
                    "certificate": bool(program and program_issues_certificates(program))})
    return out


# --- refunds (D4.6) ------------------------------------------------------------------------------

def record_partial_refund(purchase, *, amount_minor, reason, idempotency_key, provider_reference, actor):
    """Record a partial refund confirmed outside WSF (e.g. Paystack). Access
    is NOT changed: no individual course is taken out of a bundle, because
    no approved policy says which one. A full refund goes through the
    existing refund action, which ends every grant of that purchase only.

    Duplicate-safe: the same idempotency key returns the first record. The
    total of partial refunds must stay below the amount paid (a refund of
    everything is a full refund). Same currency as the payment, integers."""
    from app.models.bundles import PurchasePartialRefund
    from app.models.resource import ResourcePayment

    key = (idempotency_key or "").strip()
    if not key or len(key) > 100:
        _err("An idempotency key (e.g. the provider's refund reference) is required.", idempotencyKey=["Required."])
    if not isinstance(amount_minor, int) or isinstance(amount_minor, bool) or amount_minor <= 0:
        _err("The amount must be a whole number of minor units above zero.", amountMinor=["Invalid."])
    reason = (reason or "").strip()
    if not reason:
        _err("Please give a reason.", reason=["Required."])
    locked = ResourcePurchase.query.with_for_update().populate_existing().filter_by(id=purchase.id).one()
    existing = PurchasePartialRefund.query.filter_by(idempotency_key=key).first()
    if existing is not None:
        db.session.commit()
        if existing.purchase_id != locked.id:
            _err("That idempotency key was used for another order.", 409, "idempotency_conflict")
        return existing, False
    if locked.status != "active":
        db.session.commit()
        _err("This order was already refunded or revoked.", 409, "purchase_inactive")
    payment = ResourcePayment.query.filter_by(purchase_id=locked.id).order_by(ResourcePayment.id).first()
    if payment is None:
        db.session.commit()
        _err("This order has no confirmed payment.", 409, "payment_not_confirmed")
    already = db.session.query(db.func.coalesce(db.func.sum(PurchasePartialRefund.amount_minor), 0)) \
        .filter(PurchasePartialRefund.purchase_id == locked.id).scalar()
    if already + amount_minor >= payment.amount_subunits:
        db.session.commit()
        _err("Partial refunds must stay below the amount paid. Record a full refund instead.", 422,
             "refund_exceeds_payment", alreadyRefunded=int(already), paid=payment.amount_subunits)
    row = PurchasePartialRefund(purchase_id=locked.id, amount_minor=amount_minor, currency=payment.currency,
                                reason=reason[:500], idempotency_key=key,
                                provider_reference=(provider_reference or "").strip()[:100] or None,
                                recorded_by_id=actor.id if actor else None)
    db.session.add(row)
    db.session.flush()
    # Batch D6a: the affiliate commission follows the refund (pro rata).
    from app.services.affiliates import on_purchase_refunded

    on_purchase_refunded(locked, f"refund:partial:{row.id}", actor=actor)
    db.session.commit()
    log_action(actor, "purchase.partial_refund_recorded", "ResourcePurchase", locked.id,
               changes={"orderNumber": locked.order_number, "amountMinor": amount_minor,
                        "currency": payment.currency, "accessChanged": False})
    return row, True
