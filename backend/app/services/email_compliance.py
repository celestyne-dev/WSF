"""Hardening Batch C3: which email workflows depend on the organisation's
postal address (Settings -> Site Identity -> Postal address).

Facts only. The address is never invented or defaulted. A blank address
never blocks an email: transactional email keeps working and its footer
simply omits the address. Marketing (the WSF Weekly newsletter, sent through
an external service after a staff export) should not be sent until the
address is set; Studio warns at every export point. Having the field set is
not, on its own, a claim of legal compliance.
"""

SETTINGS_PATH = "/admin/settings#postal-address"

# Sent by WSF itself. Never blocked by a missing address.
TRANSACTIONAL_EMAILS = (
    "password reset",
    "email address verification",
    "account deletion confirmation and cancellation link",
    "inactive-account deletion warning",
    "purchase receipts, access, activation and recovery links",
    "course enrolment and other learning notifications",
    "event registration confirmation",
    "newsletter subscription confirmation (double opt-in)",
)

# Optional email WSF sends (opt-in, one-click unsubscribe). Sent with or
# without an address; the footer includes the address once it is set.
OPTIONAL_EMAILS = ("comment reply notifications",)

# Marketing that leaves WSF through a staff export. This is what the address
# is needed for before sending.
MARKETING_WORKFLOWS = (
    "WSF Weekly newsletter issues (export recipients, then send through the external service)",
    "any subscriber-list export used for a marketing send",
)


def postal_address():
    from app.services.site_settings import get_site_identity_raw

    return " ".join((get_site_identity_raw().get("postal_address") or "").split())


def email_compliance_status():
    address_set = bool(postal_address())
    return {
        "postalAddressSet": address_set,
        "settingsPath": SETTINGS_PATH,
        "marketingNeedsAddress": list(MARKETING_WORKFLOWS),
        "transactionalUnaffected": list(TRANSACTIONAL_EMAILS),
        "optionalEmails": list(OPTIONAL_EMAILS),
        "message": (
            "The postal address is set and appears in every WSF email footer. Exported newsletter emails must "
            "also carry it and a working unsubscribe link in the sending service."
            if address_set else
            "No postal address is set (Settings → Site Identity → Postal address). Do not send newsletter "
            "marketing until it is. Transactional emails such as password resets and receipts keep working; "
            "their footer leaves the address out."
        ),
    }
