"""Standalone course purchases (LearningProgram with access_type "product").

Reuses the premium-Resource payment pipeline (ResourcePayment /
ResourcePurchase with learning_program_id set): same snapshots,
verification, webhook, idempotency and delivery. This module decides
eligibility, the price, and what an active course purchase entitles.

Eligible programmes: published, access_type "product", linked to an active
digital Product with a price > 0, and either WSF-owned or (Batch D2) a
partner programme that partner_checkout.partner_ineligibility() allows;
partner checkout is off unless the `partnerCheckout` switch is on. Free, Circle-only and external programmes keep their own paths;
WSF Circle and Lifetime stay independent entitlements (a course purchase is
never converted into, or derived from, a membership).

Price: the linked Product's price (sale price when set), the single price
Studio already manages for it, so the Shop and the checkout can never show
different amounts. Products have one currency; no FX conversion.

Checkout modes: "account" (sign in, then pay — every existing programme)
or "purchase_first" (pay with an email, then activate an account; the
emailed link + a verified account with the same email claims it).
"""
from collections import namedtuple

from app.extensions import db
from app.models.resource import ResourcePurchase
from app.services.money import legacy_whole_units_to_minor
from app.utils.responses import ApiError

CHECKOUT_MODES = ("account", "purchase_first")
DIGITAL_PRODUCT_TYPES = ("digital", "downloadable")
CoursePrice = namedtuple("CoursePrice", "currency amount_minor")


def course_ineligibility(program):
    """None if the programme can be sold through WSF checkout, else why."""
    if program.access_type != "product":
        return "Only programmes with Product access can be bought on their own."
    partner_program = program.provider_organization_id is not None \
        or getattr(program, "provider_organization", None) is not None
    if partner_program:
        from app.services.partner_checkout import NOT_SOLD, is_enabled

        if not is_enabled("partnerCheckout"):
            return NOT_SOLD
    product = program.product
    if product is None:
        return "Link this programme to a Product first."
    if product.type not in DIGITAL_PRODUCT_TYPES:
        return "The linked Product must be a digital product."
    if product.status != "active" or not product.is_active:
        return "The linked Product isn't active."
    price = course_price(program)
    if price is None:
        return "The linked Product needs a price above zero."
    if partner_program:
        # Batch D2: a partner programme is sold only under an active
        # agreement with every prerequisite in place (partner_checkout.py).
        from app.services.partner_checkout import partner_ineligibility

        return partner_ineligibility(program, price.currency)
    return None


def checkout_mode_error(program, mode):
    if mode not in CHECKOUT_MODES:
        return "Checkout mode must be 'account' or 'purchase_first'."
    if mode == "purchase_first":
        reason = course_ineligibility(program)
        if reason:
            return f"Purchase-first checkout isn't available: {reason}"
    return None


def course_price(program):
    product = program.product
    if product is None:
        return None
    whole = product.sale_price if product.sale_price is not None else product.price
    if not whole or whole <= 0 or not product.currency:
        return None
    return CoursePrice(product.currency.strip().upper(), legacy_whole_units_to_minor(whole, product.currency.upper()))


def ensure_course_payable(program, requested_currency=None):
    from app.services.payment_providers import TRANSACTION_RESOURCE_PURCHASE
    from app.services.payment_settings import ensure_checkout_or_error

    if program.status != "published":
        raise ApiError("This course isn't available.", 404, code="not_found")
    reason = course_ineligibility(program)
    if reason:
        raise ApiError("This course can't be bought online.", 422, code="course_not_payable")
    price = course_price(program)
    if requested_currency and requested_currency.strip().upper() != price.currency:
        raise ApiError("This course isn't available in that currency.", 422, code="currency_not_available")
    return price, ensure_checkout_or_error(price.currency, TRANSACTION_RESOURCE_PURCHASE)


def active_course_purchase(user, program):
    if user is None:
        return None
    return ResourcePurchase.query.filter_by(user_id=user.id, learning_program_id=program.id, status="active").first()


def has_course_purchase(user, program):
    """An active purchase that unlocks the programme: bought on its own, or
    (Batch D4) granted by an active bundle purchase."""
    if active_course_purchase(user, program) is not None:
        return True
    from app.services.course_bundles import has_bundle_grant

    return has_bundle_grant(user, program)


def public_course_pricing(program):
    """Public payload for the programme page / Shop: price and whether it can
    be bought now (and how)."""
    from app.services.money import format_money
    from app.services.payment_providers import TRANSACTION_RESOURCE_PURCHASE
    from app.services.payment_settings import available_checkout_currencies, get_payment_settings

    if course_ineligibility(program) is not None:
        return None
    price = course_price(program)
    available = available_checkout_currencies([price.currency], TRANSACTION_RESOURCE_PURCHASE, get_payment_settings())
    payload = {"currency": price.currency, "amountMinor": price.amount_minor,
               "formatted": format_money(price.amount_minor, price.currency),
               "checkoutAvailable": price.currency in available, "checkoutMode": program.checkout_mode}
    if program.provider_organization_id is not None:
        from app.services.partner_checkout import disclosures

        payload["partner"] = disclosures(program)
    return payload


# --- entitlement --------------------------------------------------------------------------------

def _enrol(purchase, user):
    from app.services.learning_enrollments import enroll

    program = purchase.learning_program
    try:
        enroll(program, user)  # idempotent; unique per (programme, user)
    except ApiError:
        db.session.rollback()  # e.g. programme unpublished since; access still follows the purchase


def after_course_purchase(purchase):
    """A verified course purchase owned by an account: enrol the learner (an
    existing enrolment, with its progress, is kept/reactivated, never
    duplicated). Guest purchases wait for activation (claim)."""
    if purchase.user_id is not None and purchase.status == "active":
        _enrol(purchase, purchase.user)


def enrol_claimed_courses(user, order_numbers):
    for purchase in ResourcePurchase.query.filter(ResourcePurchase.order_number.in_(order_numbers),
                                                  ResourcePurchase.learning_program_id.isnot(None),
                                                  ResourcePurchase.user_id == user.id).all():
        _enrol(purchase, user)
    # Batch D4: a claimed guest bundle purchase enrols every granted course.
    from app.services.course_bundles import after_bundle_purchase

    for purchase in ResourcePurchase.query.filter(ResourcePurchase.order_number.in_(order_numbers),
                                                  ResourcePurchase.course_bundle_id.isnot(None),
                                                  ResourcePurchase.user_id == user.id).all():
        after_bundle_purchase(purchase)
