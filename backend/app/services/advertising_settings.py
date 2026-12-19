"""Studio -> Settings -> Advertising: Google AdSense configuration.

Phase 1 of the AdSense rollout (see the readiness audit). This module only
STORES configuration and serves /ads.txt; nothing here loads an ad script,
changes the Content Security Policy or renders an ad unit. Those arrive in
later phases and must read `advertising_active()`, which is False unless an
owner has entered a publisher ID, switched advertising on, and the
emergency switch is off.

Everything is OFF by default:
- enabled = False, emergencyOff = False, testMode = True, no publisher ID.

Only bare identifiers are stored, validated against AdSense's exact formats
(never a script, snippet, URL or HTML), mirroring tracking_settings.py:
- publisherId: "ca-pub-" + 16 digits ("pub-..." is accepted and normalised).
- slots.*: a numeric ad unit ID (10 digits in AdSense's code snippets).

Advertising stays a separate setting from the commerce activation flags
(commerce_activation.py): turning ads on or off never touches checkout,
WSF Circle or individual purchases.

/ads.txt is served whenever a publisher ID is saved, whether or not ads are
switched on: Google checks it while reviewing the site, before any ad runs,
and the file only declares who may sell the site's inventory.
"""
import re

from app.extensions import db
from app.models.cms import SiteSetting

ADVERTISING_KEY = "advertising"

SLOT_KEYS = ("inArticle1", "inArticle2", "sidebar", "listing")

# Google's certification authority ID for AdSense, as given in Google's own
# ads.txt guidance. Fixed: it is the same for every AdSense publisher.
GOOGLE_ADS_TXT_CERT_ID = "f08c47fec0942fa0"

_PUBLISHER_RE = re.compile(r"^ca-pub-[0-9]{16}$")
_SLOT_RE = re.compile(r"^[0-9]{8,12}$")


class AdvertisingSettingsError(ValueError):
    pass


def _defaults():
    return {
        "enabled": False,
        "emergencyOff": False,
        "testMode": True,
        "publisherId": "",
        "slots": {key: "" for key in SLOT_KEYS},
    }


def get_advertising_settings():
    """The saved configuration, with anything malformed in storage dropped
    back to its safe default."""
    setting = db.session.get(SiteSetting, ADVERTISING_KEY)
    stored = setting.value if setting is not None and isinstance(setting.value, dict) else {}
    out = _defaults()
    for key in ("enabled", "emergencyOff", "testMode"):
        if isinstance(stored.get(key), bool):
            out[key] = stored[key]
    publisher = stored.get("publisherId")
    if isinstance(publisher, str) and _PUBLISHER_RE.match(publisher):
        out["publisherId"] = publisher
    slots = stored.get("slots") if isinstance(stored.get("slots"), dict) else {}
    for key in SLOT_KEYS:
        value = slots.get(key)
        if isinstance(value, str) and _SLOT_RE.match(value):
            out["slots"][key] = value
    # A stored "enabled" without a publisher ID can never mean "on".
    if not out["publisherId"]:
        out["enabled"] = False
    return out


def advertising_active():
    """True only when ads may run anywhere at all. Page-level eligibility,
    member ad-free status and consent are decided on top of this in later
    phases; nothing consumes it yet."""
    settings = get_advertising_settings()
    return bool(settings["enabled"] and settings["publisherId"] and not settings["emergencyOff"])


def ads_txt_body():
    """The /ads.txt contents, or None when no publisher ID is saved."""
    publisher = get_advertising_settings()["publisherId"]
    if not publisher:
        return None
    # ads.txt uses the "pub-" form, without the "ca-" prefix.
    return f"google.com, {publisher[3:]}, DIRECT, {GOOGLE_ADS_TXT_CERT_ID}\n"


def _clean_publisher(raw):
    if not isinstance(raw, str):
        raise AdvertisingSettingsError("publisherId must be text.")
    cleaned = raw.strip().lower()
    if cleaned.startswith("pub-"):
        cleaned = "ca-" + cleaned
    if cleaned and not _PUBLISHER_RE.match(cleaned):
        raise AdvertisingSettingsError(
            "Enter the AdSense publisher ID as ca-pub- followed by 16 digits, or leave it empty.")
    return cleaned


def save_advertising_settings(data):
    if not isinstance(data, dict):
        raise AdvertisingSettingsError("advertising must be an object.")
    allowed = {"enabled", "emergencyOff", "testMode", "publisherId", "slots"}
    unknown = set(data) - allowed
    if unknown:
        raise AdvertisingSettingsError(f"Unknown advertising setting(s): {', '.join(sorted(unknown))}.")
    value = get_advertising_settings()
    for key in ("enabled", "emergencyOff", "testMode"):
        if key in data:
            if not isinstance(data[key], bool):
                raise AdvertisingSettingsError(f"{key} must be true or false.")
            value[key] = data[key]
    if "publisherId" in data:
        value["publisherId"] = _clean_publisher(data["publisherId"])
    if "slots" in data:
        slots = data["slots"]
        if not isinstance(slots, dict):
            raise AdvertisingSettingsError("slots must be an object.")
        unknown_slots = set(slots) - set(SLOT_KEYS)
        if unknown_slots:
            raise AdvertisingSettingsError(f"Unknown ad slot(s): {', '.join(sorted(unknown_slots))}.")
        for key, raw in slots.items():
            if not isinstance(raw, str):
                raise AdvertisingSettingsError(f"slots.{key} must be text.")
            cleaned = raw.strip()
            if cleaned and not _SLOT_RE.match(cleaned):
                raise AdvertisingSettingsError(
                    f"Enter the numeric AdSense ad unit ID for {key}, or leave it empty.")
            value["slots"][key] = cleaned
    if value["enabled"] and not value["publisherId"]:
        raise AdvertisingSettingsError("Save a publisher ID before switching advertising on.")
    setting = db.session.get(SiteSetting, ADVERTISING_KEY)
    if setting is None:
        setting = SiteSetting(key=ADVERTISING_KEY)
        db.session.add(setting)
    setting.value = value
    return value
