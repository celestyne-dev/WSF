"""Studio -> Settings -> Advertising -> Consent: Google Privacy & messaging.

AdSense Phase 2 (see the readiness audit). Google's own certified consent
management platform (CMP), configured in AdSense under "Privacy & messaging",
shows Google's IAB TCF consent message to visitors from the EEA, the UK and
Switzerland and (Phase 5) Google's US state regulations message, with its
"Do Not Sell or Share My Personal Information" link, in the US states
selected in AdSense. The one tag serves both. This module only decides
WHETHER the site loads Google's Privacy & messaging tag; the messages
(wording, regions, languages, vendors) are created and published by the
owner inside AdSense. The browser reads Google's TCF and GPP signals
read-only (frontend/src/utils/adConsent.js); real AdSense units never load
while this is off (frontend/src/utils/adsense.js, reason cmp_required).

OFF by default: googleCmpEnabled = False. While off, nothing reaches a
browser: no public settings entry, no Content Security Policy origin, no
script, no cookie. It can only be switched on once an AdSense publisher ID is
saved (advertising_settings.py), because Google's tag URL is built from it.

Kept as its OWN SiteSetting, separate from "advertising", so turning the
consent tag on or off can never rewrite the publisher ID or /ads.txt, and is
independent of the advertising switch: consent can be collected before any
ad runs. It never touches checkout, WSF Circle, prices or payment settings.
"""
from app.extensions import db
from app.models.cms import SiteSetting
from app.services.advertising_settings import get_advertising_settings

AD_CONSENT_KEY = "ad_consent"

# Fixed origin of Google's Privacy & messaging tag. The full URL is built in
# the frontend (utils/adConsent.js) from this host and the publisher ID; no
# URL is ever typed in Studio.
GOOGLE_CMP_ORIGIN = "https://fundingchoicesmessages.google.com"


class AdConsentSettingsError(ValueError):
    pass


def _defaults():
    return {"googleCmpEnabled": False}


def get_ad_consent_settings():
    setting = db.session.get(SiteSetting, AD_CONSENT_KEY)
    stored = setting.value if setting is not None and isinstance(setting.value, dict) else {}
    out = _defaults()
    if isinstance(stored.get("googleCmpEnabled"), bool):
        out["googleCmpEnabled"] = stored["googleCmpEnabled"]
    return out


def active_ad_consent():
    """The public configuration, or None while Google's tag must not load
    (switched off, or no publisher ID saved)."""
    if not get_ad_consent_settings()["googleCmpEnabled"]:
        return None
    publisher = get_advertising_settings()["publisherId"]
    if not publisher:
        return None
    # Google's tag path uses the "pub-" form, without the "ca-" prefix.
    return {"provider": "google", "publisherId": publisher[3:]}


def save_ad_consent_settings(data):
    if not isinstance(data, dict):
        raise AdConsentSettingsError("ad_consent must be an object.")
    unknown = set(data) - {"googleCmpEnabled"}
    if unknown:
        raise AdConsentSettingsError(f"Unknown consent setting(s): {', '.join(sorted(unknown))}.")
    value = get_ad_consent_settings()
    if "googleCmpEnabled" in data:
        if not isinstance(data["googleCmpEnabled"], bool):
            raise AdConsentSettingsError("googleCmpEnabled must be true or false.")
        value["googleCmpEnabled"] = data["googleCmpEnabled"]
    if value["googleCmpEnabled"] and not get_advertising_settings()["publisherId"]:
        raise AdConsentSettingsError("Save an AdSense publisher ID before switching on Google's consent message.")
    setting = db.session.get(SiteSetting, AD_CONSENT_KEY)
    if setting is None:
        setting = SiteSetting(key=AD_CONSENT_KEY)
        db.session.add(setting)
    setting.value = value
    return value
