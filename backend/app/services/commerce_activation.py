"""Batch D feature activation (D7.7): owner-controlled switches for every
new revenue stream, stored as one SiteSetting row ("commerce_activation").

Every flag is OFF until an administrator with finance.manage turns it on;
a deployment therefore never opens a marketplace by itself. Existing WSF
course, Resource, Circle and Lifetime checkout never read these flags.

A flag is necessary, never sufficient: e.g. partner checkout also needs an
active partner, an active agreement and configured disclosures.
"""
from app.extensions import db
from app.models.cms import SiteSetting

COMMERCE_ACTIVATION_KEY = "commerce_activation"

FLAGS = {
    "partnerCheckout": "WSF checkout for partner-hosted courses",
    "partnerPublishing": "Partner self-service drafts and submission for review",
    "partnerPayouts": "Recording manual settlements to partners",
    "partnerBundles": "Partner programs inside bundles (also blocked until an allocation method is approved)",
    "bundles": "Checkout for WSF course bundles",
    "discountCodes": "Discount codes at checkout",
    "partnerPromotions": "Discount codes on partner courses (also blocked until a discount-bearing rule is approved)",
    "affiliateProgram": "Affiliate attribution and commissions",
    "affiliatePayouts": "Recording manual payments to affiliates",
    "sponsoredDiscounts": "Sponsor-linked discount codes",
}

# Capabilities that stay blocked in code whatever the flag says, because
# the owner has not approved the commercial method they need.
BLOCKED_IN_CODE = {
    "partnerBundles": "No method for splitting bundle proceeds between providers has been approved (O11).",
    "partnerPromotions": "No rule for who bears a discount on a partner course has been approved (O32).",
}


def get_activation():
    setting = db.session.get(SiteSetting, COMMERCE_ACTIVATION_KEY)
    stored = setting.value if setting is not None and isinstance(setting.value, dict) else {}
    return {flag: bool(stored.get(flag, False)) is True for flag in FLAGS}


def is_enabled(flag):
    if flag not in FLAGS:
        raise KeyError(flag)
    if flag in BLOCKED_IN_CODE:
        return False
    return get_activation()[flag]


def save_activation(raw):
    from app.utils.responses import ApiError

    if not isinstance(raw, dict):
        raise ApiError("Send an object of flags.", 422, code="validation_error")
    unknown = sorted(set(raw) - set(FLAGS))
    if unknown:
        raise ApiError(f"Unknown flag(s): {', '.join(unknown)}.", 422, code="validation_error")
    current = get_activation()
    for key, value in raw.items():
        if not isinstance(value, bool):
            raise ApiError(f"{key} must be true or false.", 422, code="validation_error")
        current[key] = value
    setting = db.session.get(SiteSetting, COMMERCE_ACTIVATION_KEY)
    if setting is None:
        setting = SiteSetting(key=COMMERCE_ACTIVATION_KEY)
        db.session.add(setting)
    setting.value = current
    return current


def activation_payload():
    current = get_activation()
    return [{"key": k, "label": label, "enabled": current[k], "blockedReason": BLOCKED_IN_CODE.get(k)}
            for k, label in FLAGS.items()]
