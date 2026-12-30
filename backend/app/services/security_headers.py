"""HTTP security headers for every Flask response.

All responses:
  X-Content-Type-Options: nosniff
  Referrer-Policy: strict-origin-when-cross-origin
  X-Frame-Options: DENY (older browsers; CSP frame-ancestors for new ones)
  Permissions-Policy: every powerful feature WSF doesn't use is off; only
    fullscreen / picture-in-picture / encrypted-media stay available to WSF
    and the four allowlisted video players (their iframes ask for them).
  Strict-Transport-Security (HSTS_ENABLED, i.e. production, and only on an
    HTTPS request): max-age=31536000; includeSubDomains. No "preload".

HTML documents also get the Content Security Policy, built per request from
what WSF actually loads (build_csp below). It is sent as
Content-Security-Policy-Report-Only unless CSP_MODE == "enforce"; reports go
to POST /api/v1/security/csp-report (app/api/v1/security.py).

Third-party origins are added ONLY for integrations that are configured in
Studio (app/services/tracking_settings.py, and Google Privacy & messaging in
app/services/ad_consent_settings.py), so an unconfigured integration never
appears in the policy. AdSense (Phase 4) changes the policy only in live mode
(advertising on, test mode off) and only on ad-capable public documents: see
ADSENSE_SCRIPT_SRC below. Paystack needs no entry: checkout is a full-page
navigation to Paystack's own site and back, never a script, frame or fetch.
"""
import re
import secrets

from flask import current_app, has_request_context, request

from app.services.audio_embed import AUDIO_PLAYERS  # noqa: E402  (Phase 5 podcast players)

VIDEO_PLAYERS = (
    "https://www.youtube-nocookie.com",
    "https://player.vimeo.com",
    "https://fast.wistia.net",
    "https://www.loom.com",
)

# Per Google's CSP guidance for Google Analytics 4: measurement hits go to
# region-specific subdomains, so these wildcards can't be narrowed further.
GA4_SOURCES = {
    "script-src": ["https://*.googletagmanager.com"],
    "img-src": ["https://*.google-analytics.com", "https://*.googletagmanager.com"],
    "connect-src": ["https://*.google-analytics.com", "https://*.analytics.google.com",
                    "https://*.googletagmanager.com"],
}
LINKEDIN_SOURCES = {
    "script-src": ["https://snap.licdn.com"],
    "img-src": ["https://px.ads.linkedin.com"],
    "connect-src": ["https://px.ads.linkedin.com"],
}
# AdSense Phase 2: Google Privacy & messaging (the certified consent
# message). Added only while it is switched on in Studio with a publisher ID
# (app/services/ad_consent_settings.py), under the pseudo-key "googleCmp",
# and only on documents where the browser may load Google's tag
# (consent_message_document below). Google's tag loads its scripts and
# message frame from fundingchoicesmessages.google.com.
# Phase 5.1: when it renders a message, Google's tag also loads the Google
# Fonts stylesheet and font files, and the publisher logo uploaded in the
# AdSense message editor (served from lh3.googleusercontent.com). These three
# exact hosts were reported by production browsers on womenshapingfutures.org
# while the message rendered; WSF itself self-hosts its fonts and never
# requests any of them (src/fonts.css). Google documents
# fonts.googleapis.com (stylesheets) and fonts.gstatic.com (font files) as
# the Google Fonts hosts. No wildcard, no 'unsafe-inline'.
GOOGLE_CMP_SOURCES = {
    "script-src": ["https://fundingchoicesmessages.google.com"],
    "style-src": ["https://fonts.googleapis.com"],
    "font-src": ["https://fonts.gstatic.com"],
    "img-src": ["https://fundingchoicesmessages.google.com", "https://lh3.googleusercontent.com"],
    "connect-src": ["https://fundingchoicesmessages.google.com"],
    "frame-src": ["https://fundingchoicesmessages.google.com"],
}
# Documents on which the browser never loads Google's consent tag: Studio
# (its own layout), the API, and the pages whose URL may carry a secret or
# private order state (frontend src/utils/sensitivePaths.js, mirrored here;
# a test keeps the two lists in step). They keep the stricter policy.
NON_CONSENT_MESSAGE_SECTIONS = ("/admin", "/api")
SENSITIVE_PATH_PREFIXES = (
    "/purchases/access", "/checkout/", "/recover-purchases", "/reset-password", "/verify-email",
    "/newsletter/confirm", "/newsletter/unsubscribe", "/account/deletion/cancel",
)
# AdSense Phase 4 (live mode only: advertising on AND test mode off, see
# advertising_settings.adsense_live). Google supports the AdSense ad code
# ONLY under a strict, nonce-based CSP ("Integrate the AdSense ad code with
# a Content Security Policy", AdSense Help 16283098): its serving domains
# change over time, so Google publishes no host allowlist and does not
# support one. Its documented policy is
#   script-src 'nonce-{random}' 'unsafe-inline' 'unsafe-eval' 'strict-dynamic' https: http:
#   object-src 'none'; base-uri 'none'
# On ad-capable documents only (public pages a reader can reach an article
# from; never Studio, account, sign-in, checkout or purchase-access pages),
# script-src is replaced by exactly that policy minus the plain-http
# fallback. With 'strict-dynamic', modern browsers ignore every host and
# 'unsafe-inline'; only scripts carrying this response's nonce (WSF's own
# bundle, see _insert_nonce_meta) and scripts THEY insert may run.
# 'unsafe-inline' and https: are fallbacks for browsers without CSP Level 3.
# Google's policy leaves frame, image and connection sources unrestricted
# (ads render in Google frames whose hosts are not published); here they gain
# the https: scheme only (never http:, never *). object-src, base-uri,
# form-action, frame-ancestors and default-src stay as they are.
ADSENSE_SCRIPT_SRC = ("'strict-dynamic'", "'unsafe-eval'", "'unsafe-inline'", "https:")
ADSENSE_HTTPS_DIRECTIVES = ("frame-src", "img-src", "connect-src")
# Documents that never carry advertising keep the allowlist policy, so a
# Studio, account or payment page is never served the ad policy.
NON_AD_DOCUMENT_PREFIXES = (
    "/admin", "/api", "/account", "/login", "/register", "/signup", "/forgot-password", "/reset-password",
    "/change-password", "/verify-email", "/checkout", "/purchases", "/recover-purchases", "/newsletter/confirm",
    "/newsletter/unsubscribe",
)
META_SOURCES = {
    "script-src": ["https://connect.facebook.net"],
    "img-src": ["https://www.facebook.com"],
    "connect-src": ["https://www.facebook.com"],
}

REPORT_PATH = "/api/v1/security/csp-report"
HSTS_VALUE = "max-age=31536000; includeSubDomains"

_POWERFUL_FEATURES_OFF = (
    "accelerometer", "ambient-light-sensor", "autoplay", "bluetooth", "browsing-topics", "camera",
    "display-capture", "geolocation", "gyroscope", "hid", "idle-detection", "magnetometer", "microphone",
    "midi", "payment", "publickey-credentials-get", "screen-wake-lock", "serial", "usb", "xr-spatial-tracking",
)


def permissions_policy():
    players = " ".join(f'"{origin}"' for origin in VIDEO_PLAYERS)
    shared = [f"{feature}=(self {players})" for feature in ("fullscreen", "picture-in-picture", "encrypted-media")]
    return ", ".join([f"{feature}=()" for feature in _POWERFUL_FEATURES_OFF] + shared)


def csp_nonce():
    """One random nonce per request (for the style tag a UI library injects)."""
    if not has_request_context():
        return None
    # Stored on the request itself (not `g`, which an outer app context can
    # share between requests): a fresh nonce for every request.
    if "wsf.csp_nonce" not in request.environ:
        request.environ["wsf.csp_nonce"] = secrets.token_urlsafe(16)
    return request.environ["wsf.csp_nonce"]


def build_csp(trackers, nonce=None):
    """The policy as {directive: [sources]}. `trackers` = configured IDs
    (tracking_settings.active_trackers())."""
    policy = {
        "default-src": ["'self'"],
        "script-src": ["'self'"],
        # The static stylesheet is 'self'; the nonce covers the one <style>
        # element react-toastify inserts at runtime (it accepts the nonce).
        "style-src": ["'self'"] + ([f"'nonce-{nonce}'"] if nonce else []),
        # data:/blob: for locally generated previews (media uploads, QR codes).
        "img-src": ["'self'", "data:", "blob:"],
        "font-src": ["'self'"],
        "connect-src": ["'self'"],
        "media-src": ["'self'"],
        "frame-src": list(VIDEO_PLAYERS) + list(AUDIO_PLAYERS),
        "object-src": ["'none'"],
        "base-uri": ["'self'"],
        "form-action": ["'self'"],
        "frame-ancestors": ["'none'"],
        "manifest-src": ["'self'"],
        "worker-src": ["'self'"],
    }
    for key, sources in (("ga4MeasurementId", GA4_SOURCES), ("linkedinPartnerId", LINKEDIN_SOURCES),
                         ("metaPixelId", META_SOURCES), ("googleCmp", GOOGLE_CMP_SOURCES)):
        if trackers.get(key):
            for directive, extra in sources.items():
                policy[directive] = policy[directive] + [s for s in extra if s not in policy[directive]]
    if trackers.get("adsense"):
        policy = apply_adsense_policy(policy, nonce)
    return policy


def consent_message_document(path):
    """True for a document on which Google's consent tag may load (a single
    page navigation keeps the first document's policy, and the browser
    loads the tag only when the first document allowed it)."""
    path = path or "/"
    if any(path == section or path.startswith(section + "/") for section in NON_CONSENT_MESSAGE_SECTIONS):
        return False
    # Same plain prefix test as the browser's isSensitivePath.
    return not any(path.startswith(prefix) for prefix in SENSITIVE_PATH_PREFIXES)


def adsense_document(path):
    """True for a public document an ad-capable article can be reached from
    (single-page navigation keeps the first document's policy)."""
    path = path or "/"
    return not any(path == prefix or path.startswith(prefix + "/") for prefix in NON_AD_DOCUMENT_PREFIXES)


def apply_adsense_policy(policy, nonce):
    """Google's strict AdSense CSP on top of the WSF policy (live mode,
    ad-capable documents only). Without a nonce nothing changes: a strict
    policy cannot work without one."""
    if not nonce:
        return policy
    policy["script-src"] = [f"'nonce-{nonce}'", *ADSENSE_SCRIPT_SRC]
    for directive in ADSENSE_HTTPS_DIRECTIVES:
        if "https:" not in policy[directive]:
            policy[directive] = policy[directive] + ["https:"]
    return policy


def serialize_csp(policy, report_uri=REPORT_PATH):
    parts = [f"{name} {' '.join(sources)}" for name, sources in policy.items()]
    # report-uri only: verified end to end in Chromium (reports reach
    # app/api/v1/security.py). report-to / Reporting-Endpoints are left out on
    # purpose: when present Chromium sends ONLY through the Reporting API,
    # whose out-of-band delivery could not be verified here.
    parts.append(f"report-uri {report_uri}")
    return "; ".join(parts)


def csp_header_name():
    mode = (current_app.config.get("CSP_MODE") or "report-only").strip().lower()
    return "Content-Security-Policy" if mode == "enforce" else "Content-Security-Policy-Report-Only"


def _is_html(response):
    return (response.mimetype or "") == "text/html"


# One pass over the document: a <script> element is matched together with its
# body, so text inside a JSON data block (bootstrap, JSON-LD) can never be
# mistaken for a tag and rewritten. Only executable scripts and modulepreload
# links get the nonce; data blocks need none and stay byte-for-byte as built.
_TAG_RE = re.compile(r"(<script\b[^>]*>)(.*?)(</script\s*>)|(<link\b[^>]*>)", re.IGNORECASE | re.DOTALL)
_DATA_TYPE_RE = re.compile(r"\btype\s*=\s*[\"']?application/(?:ld\+)?json", re.IGNORECASE)
_MODULEPRELOAD_RE = re.compile(r"\brel\s*=\s*[\"']?modulepreload", re.IGNORECASE)
_NONCE_ATTR_RE = re.compile(r"\bnonce\s*=", re.IGNORECASE)


def _nonce_tags(body, nonce):
    def add(tag, name):
        if _NONCE_ATTR_RE.search(tag):
            return tag
        return f'<{name} nonce="{nonce}"' + tag[len(name) + 1:]

    def sub(match):
        if match.group(4) is not None:
            link = match.group(4)
            return add(link, "link") if _MODULEPRELOAD_RE.search(link) else link
        opening, inner, closing = match.group(1), match.group(2), match.group(3)
        if not _DATA_TYPE_RE.search(opening):
            opening = add(opening, "script")
        return opening + inner + closing

    return _TAG_RE.sub(sub, body)


def _insert_nonce_meta(response, nonce, strict=False):
    """Server-rendered HTML carries the nonce so the app can hand it to the
    library that injects a <style> element. AdSense Phase 4 (strict=True,
    only while live AdSense applies to this document): every executable
    <script> element and modulepreload link also carries it, so the bundle
    still loads under the strict 'strict-dynamic' policy. Every other
    document is served exactly as before; JSON data blocks never change."""
    if response.direct_passthrough or response.is_streamed:
        return
    body = response.get_data(as_text=True)
    if 'name="csp-nonce"' in body or "</head>" not in body:
        return
    body = body.replace("</head>", f'<meta name="csp-nonce" content="{nonce}">\n</head>', 1)
    if strict:
        body = _nonce_tags(body, nonce)
    response.set_data(body)


def apply_security_headers(response):
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers["Permissions-Policy"] = permissions_policy()
    if current_app.config.get("HSTS_ENABLED") and request.is_secure:
        response.headers["Strict-Transport-Security"] = HSTS_VALUE
    if _is_html(response):
        from app.services.tracking_settings import active_trackers

        nonce = csp_nonce()
        from app.services.ad_consent_settings import active_ad_consent

        try:
            trackers = active_trackers()
        except Exception:  # a settings read must never break page delivery
            trackers = {}
        try:
            if consent_message_document(request.path) and active_ad_consent():
                trackers = {**trackers, "googleCmp": True}
        except Exception:
            pass
        try:
            from app.services.advertising_settings import adsense_live

            if adsense_document(request.path) and adsense_live():
                trackers = {**trackers, "adsense": True}
        except Exception:  # a settings read must never break page delivery
            pass
        response.headers[csp_header_name()] = serialize_csp(build_csp(trackers, nonce))
        _insert_nonce_meta(response, nonce, strict=bool(trackers.get("adsense")))
    return response
