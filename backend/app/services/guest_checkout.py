"""Guest checkout: which items may be bought without an account, the
Studio-managed checkout/delivery settings, and the browser-bound checkout
session.

Checkout modes (server-enforced; the Studio editor only offers the valid
ones):
- "guest"   — pay with an email address, no account. Only for a published
              premium Resource (a standalone paid download). Never for
              member_only/circle_only/free resources: guest mode can never
              make membership content purchasable or public.
- "account" — sign in first (the pre-existing behaviour, and what every
              existing Resource keeps until an editor changes it). WSF
              Circle and Lifetime memberships are always account-only and
              have no checkout-mode setting at all.

Security-critical values are NOT in the CMS: payment verification, token
entropy, hashing, and the hard minimum/maximum token lifetimes below.
"""
import hashlib
import secrets

from flask import current_app

from app.extensions import db
from app.models.cms import SiteSetting
from app.utils.responses import ApiError

SETTINGS_KEY = "commerce_checkout"
CHECKOUT_COOKIE = "wsf_checkout"
CHECKOUT_COOKIE_PATH = "/api/v1/checkout"
CHECKOUT_COOKIE_MAX_AGE = 24 * 3600

# (default, min, max). Bounds are code, not CMS: an editor can shorten or
# lengthen within them but never make links permanent or instant.
TOKEN_BOUNDS = {
    "accessLinkDays": (30, 1, 90),          # emailed "access your purchase" link
    "recoveryLinkMinutes": (60, 15, 240),   # emailed recovery link
    "downloadLinkMinutes": (10, 2, 60),     # one download authorization
}
TEXT_FIELDS = {
    "checkoutHeading": "Secure checkout",
    "checkoutIntro": "",
    "supportEmail": "",
    "confirmationHeading": "Thank you for your purchase!",
    "confirmationMessage": "",
    "downloadInstructions": "",
    "recoveryIntro": "",
    "accountInvitation": "Want to keep all your purchases in one place? Create a free Women Shaping Futures account.",
    "emailIntro": "",
}
TEXT_MAX = 1000


class CheckoutSettingsError(ValueError):
    pass


def get_checkout_settings():
    row = db.session.get(SiteSetting, SETTINGS_KEY)
    stored = row.value if row and isinstance(row.value, dict) else {}
    out = {"guestCheckoutEnabled": stored.get("guestCheckoutEnabled", True) is not False}
    for key, (default, low, high) in TOKEN_BOUNDS.items():
        value = stored.get(key)
        out[key] = value if isinstance(value, int) and not isinstance(value, bool) and low <= value <= high else default
    for key, default in TEXT_FIELDS.items():
        value = stored.get(key)
        out[key] = value.strip() if isinstance(value, str) else default
    return out


def checkout_settings_payload():
    return {**get_checkout_settings(),
            "bounds": {k: {"default": d, "min": lo, "max": hi} for k, (d, lo, hi) in TOKEN_BOUNDS.items()}}


def save_checkout_settings(data):
    if not isinstance(data, dict):
        raise CheckoutSettingsError("Checkout settings must be an object.")
    allowed = {"guestCheckoutEnabled", "bounds", *TOKEN_BOUNDS, *TEXT_FIELDS}
    unknown = set(data) - allowed
    if unknown:
        raise CheckoutSettingsError(f"Unknown checkout setting(s): {', '.join(sorted(unknown))}.")
    current = get_checkout_settings()
    if "guestCheckoutEnabled" in data:
        if not isinstance(data["guestCheckoutEnabled"], bool):
            raise CheckoutSettingsError("guestCheckoutEnabled must be true or false.")
        current["guestCheckoutEnabled"] = data["guestCheckoutEnabled"]
    for key, (_d, low, high) in TOKEN_BOUNDS.items():
        if key in data:
            value = data[key]
            if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
                raise CheckoutSettingsError(f"{key}: a whole number from {low} to {high}.")
            current[key] = value
    for key in TEXT_FIELDS:
        if key in data:
            value = data[key]
            if value is not None and not isinstance(value, str):
                raise CheckoutSettingsError(f"{key} must be text.")
            value = (value or "").strip()
            if len(value) > TEXT_MAX:
                raise CheckoutSettingsError(f"{key}: at most {TEXT_MAX} characters.")
            if key == "supportEmail" and value and ("@" not in value or " " in value):
                raise CheckoutSettingsError("supportEmail must be an email address.")
            current[key] = value
    row = db.session.get(SiteSetting, SETTINGS_KEY)
    if row is None:
        db.session.add(SiteSetting(key=SETTINGS_KEY, value=current))
    else:
        row.value = current
    return current


# --- checkout modes -----------------------------------------------------------------------------

def resource_checkout_mode_error(access_type, mode):
    """None if `mode` is allowed for a Resource with this access type."""
    if mode not in ("account", "guest"):
        return "Checkout mode must be 'account' or 'guest'."
    if mode == "guest" and access_type != "premium":
        return "Guest checkout is only available for premium (paid) resources."
    return None


def default_checkout_mode(access_type):
    """New standalone paid downloads default to guest checkout; everything
    else (and every pre-existing Resource) stays account-based."""
    return "guest" if access_type == "premium" else "account"


def plan_guest_checkout_backfill(slugs=None):
    """Premium Resources still on account-required checkout — every premium
    Resource that existed before guest checkout (migration d2e8b4c6f0a1
    deliberately left them all on "account"), and any Resource switched to
    premium afterwards while the editor carried over the non-premium
    "account" value. Read-only: [{slug, name, status, mode}] in id order,
    limited to `slugs` when given."""
    from app.models.resource import Resource

    query = Resource.query.filter(Resource.access_type == "premium", Resource.checkout_mode == "account")
    if slugs:
        query = query.filter(Resource.slug.in_(list(slugs)))
    return [{"slug": r.slug, "name": r.name, "status": r.status, "mode": r.checkout_mode}
            for r in query.order_by(Resource.id).all()]


def apply_guest_checkout_backfill(slugs=None):
    """Switches those Resources to guest checkout (checkout_mode only — no
    price, file, purchase or payment row is touched). Idempotent."""
    from app.extensions import db
    from app.models.resource import Resource

    plan = plan_guest_checkout_backfill(slugs)
    if plan:
        Resource.query.filter(Resource.slug.in_([row["slug"] for row in plan])).update(
            {Resource.checkout_mode: "guest"}, synchronize_session=False)
        db.session.commit()
    return plan


def guest_checkout_available(resource):
    return (resource.access_type == "premium" and resource.checkout_mode == "guest"
            and get_checkout_settings()["guestCheckoutEnabled"])


def ensure_guest_purchasable(resource):
    if not guest_checkout_available(resource):
        raise ApiError("This item needs a WSF account to purchase. Please sign in.", 422,
                       code="account_required")


# --- browser-bound checkout session -------------------------------------------------------------

def hash_secret(raw):
    return hashlib.sha256(raw.encode()).hexdigest()


def new_checkout_session():
    """(raw secret for the HttpOnly cookie, hash stored on the payment)."""
    raw = secrets.token_urlsafe(32)
    return raw, hash_secret(raw)


def set_checkout_cookie(response, raw):
    response.set_cookie(CHECKOUT_COOKIE, raw, max_age=CHECKOUT_COOKIE_MAX_AGE, path=CHECKOUT_COOKIE_PATH,
                        secure=current_app.config.get("REFRESH_COOKIE_SECURE", True), httponly=True, samesite="Lax")
    return response


def checkout_session_hash_from(request):
    raw = request.cookies.get(CHECKOUT_COOKIE)
    return hash_secret(raw) if raw else None
