"""Read-only legal/privacy audit helpers (`flask --app run:app
legal-pages-audit`). Never writes, never prints user data.

1. audit_legal_pages(): structure/review facts for the four core legal
   system Pages. Structural gaps are WARNINGS (headings are editorial
   choices); a missing or unpublished core legal Page is HIGHLIGHTED.
2. TECHNOLOGY_INVENTORY: the browser storage and third-party technologies
   WSF's own code actually uses, kept next to the code that creates them
   (a test checks every storage key the frontend writes is listed here).
   Names and durations are only what the code itself sets; nothing is
   invented. This is input for the real Cookie Policy, not the policy.
"""
from app.models.page import Page

LEGAL_PAGE_KEYS = ("privacy", "terms", "cookies", "editorial-policy")

# category: essential | preferences | analytics | marketing
TECHNOLOGY_INVENTORY = (
    {"name": "wsf_refresh (sign-in session cookie)", "provider": "WSF (first party)", "category": "essential",
     "purpose": ("Keeps a signed-in member signed in: lets the site get a new short-lived access token after a "
                 "page load. Holds only a random identifier; the server stores just its hash and can revoke it."),
     "storage": ("cookie: HttpOnly (not readable by JavaScript), Secure, SameSite=Strict, "
                 "Path=/api/v1/auth/refresh (sent to no other address)"),
     "duration": ("30 days from sign-in (Max-Age), or until sign-out, a password reset or account deactivation "
                  "revokes it. The access token itself is never stored: it lives in page memory and expires "
                  "after 30 minutes."),
     "consentRequired": False},
    {"name": "wsf_checkout (guest checkout session cookie)", "provider": "WSF (first party)", "category": "essential",
     "purpose": ("Lets only the browser that started a guest checkout see that order's confirmation and download "
                 "the purchase straight away. Holds only a random secret; the server stores its hash."),
     "storage": "cookie: HttpOnly, Secure, SameSite=Lax, Path=/api/v1/checkout",
     "duration": "24 hours (Max-Age); set only when a guest checkout is started.",
     "consentRequired": False},
    {"name": "wsf_cookie_consent", "provider": "WSF (first party)", "category": "essential",
     "purpose": "Remembers the visitor's cookie choices (version, time, categories).", "storage": "localStorage",
     "duration": ("12 calendar months from the choice, then removed and the visitor is asked again; "
                  "asked again immediately if the consent version changes sooner."),
     "consentRequired": False},
    # One browser key, two storage modes (frontend/src/utils/newsletterPopup.js
    # popupStorageFor / syncPopupStorage): sessionStorage without Preferences
    # consent, localStorage with it. Each mode is its own inventory entry.
    {"name": "WSF newsletter popup \u2014 session state", "provider": "WSF (first party)", "category": "essential",
     "purpose": ("Prevents the newsletter popup from interrupting again during the current browser session when "
                 "persistent Preferences storage has not been allowed. It does not persist across visits."),
     "storage": "sessionStorage (wsf_newsletter_popup)",
     "duration": "Until the browser tab/session ends (the browser then deletes it).",
     "consentRequired": False},
    {"name": "WSF newsletter popup \u2014 persistent preference", "provider": "WSF (first party)",
     "category": "preferences",
     "purpose": ("Remembers across visits that the visitor closed the newsletter popup or signed up, so it is not "
                 "shown again for the configured period. Used only with Preferences consent; withdrawing "
                 "Preferences deletes it (a session-only copy is kept instead)."),
     "storage": "localStorage (wsf_newsletter_popup)",
     "duration": ("Effective: suppresses the popup for the Studio dismissal period after closing it (default 14 days, "
                  "configurable 1-365) or the post-signup period after signing up (default 365 days, configurable "
                  "1-3650). Physical: the browser keeps the stored value until it is cleared, Preferences is "
                  "withdrawn, or the next close/signup overwrites it; after its period it no longer suppresses "
                  "anything."),
     "consentRequired": True},
    {"name": "wsf-reflection:* / wsf-checklist:*", "provider": "WSF (first party)", "category": "essential",
     "purpose": "Saves a learner's own reflection answers and checklist ticks on their device (never sent to WSF).",
     "storage": "localStorage", "duration": "Until cleared by the learner.", "consentRequired": False},
    {"name": "wsf-editor-draft:* (Studio unsaved-changes safety copy)", "provider": "WSF (first party)",
     "category": "essential",
     "purpose": ("Studio staff only: keeps a copy of an editor's unsaved changes in the same browser tab, so a "
                 "refresh, the Back button or an expired sign-in does not lose work. Scoped to the staff account "
                 "and the record; holds only the editable fields, never sign-in tokens or passwords."),
     "storage": "sessionStorage",
     "duration": ("Until the changes are saved or discarded, the browser tab's session ends, or 7 days, "
                  "whichever comes first."),
     "consentRequired": False},
    {"name": "Self-hosted web fonts (Fraunces, Inter)", "provider": "WSF (first party)", "category": "essential",
     "purpose": ("Typefaces for the site, served from WSF's own server (no request to Google or any other "
                 "font service). Licensed under the SIL Open Font License 1.1."),
     "storage": "none (static file; the browser's ordinary HTTP cache)",
     "duration": "Not stored by WSF in the browser; the files are cached like any page asset.", "consentRequired": False},
    # Batch D6a: affiliate referral (frontend/src/utils/referral.js). Without
    # Marketing consent the referral lives in page memory only (nothing is
    # written to the browser); with it, this one key is kept.
    {"name": "wsf_referral (affiliate referral, kept across visits)", "provider": "WSF (first party)",
     "category": "marketing", "activationFlag": "affiliateProgram",
     "purpose": ("Remembers which affiliate's link the visitor followed (the public referral code and when), so "
                 "a later purchase can be credited to that affiliate. Holds no personal data. Used only with "
                 "Marketing consent; without it the referral is kept in page memory only and lost on reload. "
                 "Withdrawing Marketing consent deletes it; the visitor can also remove it from the referral notice."),
     "storage": "localStorage (wsf_referral)",
     "duration": ("Until the visitor removes it or withdraws consent, a newer referral link replaces it, or 365 days; "
                  "the server credits it only within the affiliate agreement's attribution period."),
     "consentRequired": True},
    {"name": "wsf_acquisition", "provider": "WSF (first party)", "category": "analytics",
     "purpose": "Records how the visitor arrived (referrer/UTM) for WSF's own analytics events.",
     "storage": "sessionStorage", "duration": "Browser session.", "consentRequired": True},
    {"name": "WSF analytics events (POST /api/v1/analytics/events)", "provider": "WSF (first party)", "category": "analytics",
     "purpose": "Counts engagement events (e.g. clicks, sign-ups) in WSF's own database.", "storage": "none (server request)",
     "duration": "Not stored in the browser.", "consentRequired": True},
    # Functional media the visitor came for (not advertising): Preferences.
    # Loaded automatically only with Preferences consent; otherwise a
    # placeholder ("This video is hosted by {provider}. Playing it may set
    # cookies.") offers "Play video" (this one video only, no consent change)
    # and "Always allow videos" (grants Preferences).
    {"name": "Embedded video players (YouTube no-cookie, Vimeo, Wistia, Loom)", "provider": "Third party", "category": "preferences",
     "purpose": ("Plays lesson and event videos. The provider may set its own cookies/storage. Without Preferences "
                 "consent no player loads until the visitor presses Play on that video."),
     "storage": "third-party",
     "duration": "Set by the provider (not controlled by WSF).", "consentRequired": True},
    {"name": "Rate-limit counters (Redis, database fallback)", "provider": "WSF (first party, server-side)",
     "category": "essential",
     "purpose": ("Limits how often one network address can sign in, sign up, reset a password, unsubscribe or "
                 "send forms, and how often one account can post, edit or report comments, to stop abuse. "
                 "Server-side only: nothing is stored on the visitor's device."),
     "storage": "server-side (Redis; PostgreSQL only while Redis is unavailable)",
     "duration": "Each counter lasts one rate-limit window (one minute to one day), then expires.",
     "consentRequired": False},
    # Configurable third party: present in the code but INACTIVE until an ID is
    # saved in Studio (app/services/tracking_settings.py); `configKey` says
    # which setting switches it on. Runs only with its consent category.
    {"name": "Google Analytics 4 (_ga, _ga_<container-id> cookies)", "provider": "Google (third party)",
     "category": "analytics", "configKey": "ga4MeasurementId",
     "purpose": ("Measures how the site is used. Loaded only after Analytics consent, with Consent Mode v2 "
                 "(ad_storage, analytics_storage, ad_user_data, ad_personalization default to denied; only "
                 "analytics_storage is granted). Google Signals and ad personalization are off."),
     "storage": "cookies set by Google's script on WSF's domain (_ga, _ga_*)",
     "duration": ("Set by Google's script, not by WSF code. On withdrawal WSF stops measurement and deletes "
                  "the site's _ga and _ga_* cookies."),
     "consentRequired": True},
    {"name": "LinkedIn Insight Tag", "provider": "LinkedIn (third party)", "category": "marketing",
     "configKey": "linkedinPartnerId",
     "purpose": ("Campaign measurement. Loaded only with Marketing consent and never while the browser sends "
                 "Global Privacy Control."),
     "storage": "cookies/storage set by LinkedIn's script",
     "duration": ("Set by LinkedIn, not by WSF code. LinkedIn's tag has no off switch, so on withdrawal WSF "
                  "reloads the page to unload it; it never loads again without consent."),
     "consentRequired": True},
    {"name": "Meta Pixel (_fbp, _fbc cookies)", "provider": "Meta (third party)", "category": "marketing",
     "configKey": "metaPixelId",
     "purpose": ("Campaign measurement. Loaded only with Marketing consent and never with Global Privacy "
                 "Control; automatic collection of button and page details (autoConfig) is off."),
     "storage": "cookies set by Meta's script on WSF's domain (_fbp, _fbc) and Meta's own storage",
     "duration": ("Set by Meta's script, not by WSF code. On withdrawal WSF revokes consent in the pixel, "
                  "deletes the site's _fbp and _fbc cookies and reloads the page."),
     "consentRequired": True},
    # AdSense Phase 2 (app/services/ad_consent_settings.py): Google's certified
    # consent tool. Essential in the sense that a consent tool cannot itself
    # wait for consent; INACTIVE until switched on in Studio.
    {"name": "Google Privacy & messaging (certified consent message)", "provider": "Google (third party)",
     "category": "essential", "configKey": "googleCmp",
     "purpose": ("Shows the consent and privacy messages published in AdSense: Google's IAB TCF consent message "
                 "for advertising to visitors from the EEA, the UK and Switzerland, and Google's US state "
                 "regulations message (a \u201cDo Not Sell or Share My Personal Information\u201d link) in the "
                 "US states selected in AdSense. Stores the answers (IAB TCF and Global Privacy Platform strings) "
                 "so Google's ad technology can read them; WSF only reads them to decide whether to request "
                 "advertising. Loaded only while switched on in Studio (Settings \u2192 Advertising) with a "
                 "publisher ID saved; never on checkout, purchase-access, token, account or Studio pages."),
     "storage": "cookies/storage set by Google's script on WSF's domain (names chosen by Google)",
     "duration": ("Set by Google's script, not by WSF code; confirm names and lifetimes in a browser after "
                  "switching it on. Visitors change their answer through \u201cGoogle advertising choices\u201d "
                  "in Cookie settings (European message) or Google's \u201cDo Not Sell or Share\u201d link "
                  "(US states)."),
     "consentRequired": False},
    # AdSense Phase 4 ad code, inventoried in Phase 5. Marketing: requested
    # only with a positive consent answer (Google's TCF message in the EEA,
    # the UK and Switzerland; elsewhere WSF Marketing consent, no Global
    # Privacy Control and no US state opt-out). INACTIVE until advertising is
    # on with test mode off; test mode draws simulated units and contacts
    # nobody.
    {"name": "Google AdSense (display advertising)", "provider": "Google (third party)",
     "category": "marketing", "configKey": "adsense",
     "purpose": ("Shows manual Google AdSense display units on eligible public stories. Requested only while "
                 "advertising is switched on with test mode off in Studio, Google's consent message is on, and "
                 "the visitor's choices allow it: Google's consent message in the EEA, the UK and Switzerland; "
                 "elsewhere Marketing consent, no Global Privacy Control and no US state opt-out. Never for "
                 "active WSF Circle members or on checkout, account, sign-in, Studio, legal, paid-content or "
                 "sponsored pages. No Auto ads."),
     "storage": "cookies/identifiers set by Google's ad code (names chosen by Google), subject to Consent Mode",
     "duration": "Set by Google's ad code, not by WSF code; confirm names and lifetimes in a browser before going live.",
     "consentRequired": True},
    # Hardening Batch C1: LE Phase 5 audio. Same consent gate as video
    # (components/learning/AudioBlock.jsx ConsentGatedPlayer).
    {"name": "Embedded audio players (Spotify, SoundCloud, Apple Podcasts)", "provider": "Third party",
     "category": "preferences",
     "purpose": ("Plays podcast episodes linked in lessons. The provider may set its own cookies/storage. Without "
                 "Preferences consent no player loads until the visitor presses \u201cLoad player\u201d on that "
                 "item. Any other audio host is only an outbound \u201cListen\u201d link."),
     "storage": "third-party",
     "duration": "Set by the provider (not controlled by WSF).", "consentRequired": True},
    {"name": "Protected learning files and audio (short-lived access links)", "provider": "WSF (first party)",
     "category": "essential",
     "purpose": ("Lets an enrolled learner download a course file or play a course's uploaded audio. The browser "
                 "asks for a link each time; the link carries a random one-time secret whose hash is stored on the "
                 "server with the learner, file and lesson, and every request (each audio seek included) is "
                 "checked again."),
     "storage": "none (page memory and the URL of the request; no cookie or web storage)",
     "duration": ("Download links 10 minutes, audio links 30 minutes (server settings "
                  "RESOURCE_DOWNLOAD_TOKEN_TTL_MINUTES / LEARNING_AUDIO_STREAM_TOKEN_TTL_MINUTES)."),
     "consentRequired": False},
)

# Integrations that have a Studio label but NO runtime code.
INACTIVE_INTEGRATIONS = ("Google Search Console",)


# Hardening Batch C1: when each browser technology starts, and how a visitor
# stops it, read from the code that creates it. Kept beside the inventory and
# merged into each entry ("activation", "withdrawal"); a test requires both
# for every entry, so a new technology cannot be listed without them.
_BROWSER_CONTROLS = {
    "wsf_refresh": ("Set by the server when a member signs in.",
                    "Signing out, a password reset or account deactivation revokes it; the browser deletes it at Max-Age."),
    "wsf_checkout": ("Set by the server when a guest starts checkout for a guest-eligible paid resource.",
                     "Expires after 24 hours; the order itself stays with the purchase record."),
    "wsf_cookie_consent": ("Written when the visitor makes a choice in the cookie banner or Cookie settings.",
                           "Cookie settings (footer) changes it at any time; it is removed after 12 months."),
    "WSF newsletter popup \u2014 session state": ("Written when the popup is closed or used without Preferences consent.",
                                                  "Ends with the browser session."),
    "WSF newsletter popup \u2014 persistent preference": (
        "Written only while Preferences is allowed, when the popup is closed or used.",
        "Withdrawing Preferences deletes it immediately (a session-only copy replaces it)."),
    "wsf-reflection:*": ("Written when a learner types a reflection or ticks a checklist item in a lesson.",
                         "The learner clears it in the browser; it never leaves the device, so WSF cannot delete it."),
    "wsf-editor-draft:*": ("Written while a Studio editor has unsaved changes.",
                           "Removed on save, on Discard, at the end of the tab session, or after 7 days."),
    "Self-hosted web fonts": ("Requested with every page.", "Not applicable (ordinary HTTP cache)."),
    "wsf_referral": ("Written only while Marketing is allowed, when the visitor arrives through an affiliate link "
                     "(otherwise the referral stays in page memory).",
                     "Withdrawing Marketing deletes it; \u201cRemove referral\u201d on the notice deletes it at any time."),
    "wsf_acquisition": ("Written on arrival only when Analytics is allowed.",
                        "Withdrawing Analytics deletes it and stops further events."),
    "WSF analytics events": ("Sent only while Analytics is allowed.",
                             "Withdrawing Analytics stops sending immediately; stored events follow the 14-month retention."),
    "Embedded video players": ("Loaded with Preferences consent, or for one video when the visitor presses Play.",
                               "Withdrawing Preferences unloads players loaded because of consent."),
    "Rate-limit counters": ("Server-side, on the protected requests.", "Not applicable (expires with its window)."),
    "Google Analytics 4": ("Only when a Measurement ID is saved in Studio AND the visitor allows Analytics.",
                           "Withdrawing Analytics stops measurement and deletes _ga/_ga_* cookies."),
    "LinkedIn Insight Tag": ("Only when a Partner ID is saved in Studio AND the visitor allows Marketing, without GPC.",
                             "Withdrawing Marketing reloads the page so the tag is gone; it never loads again without consent."),
    "Meta Pixel": ("Only when a Pixel ID is saved in Studio AND the visitor allows Marketing, without GPC.",
                   "Withdrawing Marketing revokes consent in the pixel, deletes _fbp/_fbc and reloads the page."),
    "Google Privacy & messaging": ("Only while switched on in Studio with a publisher ID; Google decides by region "
                                   "which message, if any, is shown.",
                                   "\u201cGoogle advertising choices\u201d in Cookie settings reopens Google's European "
                                   "message; Google's \u201cDo Not Sell or Share\u201d link records a US state opt-out; "
                                   "switching it off in Studio stops it loading on the next page load."),
    "Google AdSense": ("Only on an eligible story, while advertising is on with test mode off and the consent message "
                       "on, after the visitor's choices allow it.",
                       "Withdrawing Marketing, Global Privacy Control, a US opt-out or the emergency switch stops further "
                       "ad requests at once; Google's script stays in memory until the next page load."),
    "Embedded audio players": ("Loaded with Preferences consent, or for one item when the learner presses Load player.",
                               "Withdrawing Preferences unloads players loaded because of consent."),
    "Protected learning files and audio": ("Requested only when an enrolled learner downloads a file or plays audio.",
                                           "Not applicable (expires after minutes; access is re-checked each time)."),
}


def _location(tech):
    if tech["storage"].startswith("server-side") or tech["storage"] == "none (server request)":
        return "server"
    if tech["provider"].startswith("WSF"):
        return "browser (first party)"
    return "browser (third party)"


for _tech in TECHNOLOGY_INVENTORY:
    _match = [v for k, v in _BROWSER_CONTROLS.items() if _tech["name"].startswith(k)]
    if _match:
        _tech["activation"], _tech["withdrawal"] = _match[0]
    _tech["location"] = _location(_tech)


# Hardening Batch C1: providers whose players WSF may frame. The CSP
# frame-src and the backend embed builders must agree with this list (test).
EMBED_PROVIDERS = {
    "video": {"YouTube": "https://www.youtube-nocookie.com", "Vimeo": "https://player.vimeo.com",
              "Wistia": "https://fast.wistia.net", "Loom": "https://www.loom.com"},
    "audio": {"Spotify": "https://open.spotify.com", "SoundCloud": "https://w.soundcloud.com",
              "Apple Podcasts": "https://embed.podcasts.apple.com"},
}


# Hardening Batch C1: SERVER-SIDE records (database rows, not cookies or
# browser storage, so no cookie-consent category). Each row says where the
# data lives, why, when it is created, how long the CODE keeps it, how the
# person stops it and what account deletion does. "No automatic period" is a
# fact, not a recommendation: retention periods for educational records are
# owner decision O5 and are not invented here.
SERVER_SIDE_RECORDS = (
    {"name": "Learning enrolments", "model": "learning_enrollments (LearningEnrollment)",
     "purpose": "which courses a member joined, status (active/withdrawn), last lesson",
     "activation": "the member enrols (free) or gains access (Circle, Lifetime or a course purchase)",
     "retention": "no automatic period: kept while the account exists, also after withdrawal and course archiving",
     "withdrawal": "the learner can withdraw (status 'withdrawn'; history kept) and re-enrol",
     "deletion": "deleted with the account (CASCADE), with everything below that hangs off the enrolment",
     "provider": "none (WSF database)", "privacy": "included in the account data export"},
    {"name": "Lesson progress", "model": "learning_lesson_progress",
     "purpose": "which lessons are complete", "activation": "the learner marks a lesson complete",
     "retention": "no automatic period (kept with the enrolment)", "withdrawal": "kept while withdrawn",
     "deletion": "with the enrolment / account", "provider": "none", "privacy": "in the export"},
    {"name": "Audio playback positions", "model": "learning_media_positions",
     "purpose": "resume a PROTECTED (uploaded) audio block where the learner paused; external players are never tracked",
     "activation": "an enrolled learner pauses or leaves uploaded course audio",
     "retention": "no automatic period; removed with the lesson or the enrolment", "withdrawal": "kept while withdrawn",
     "deletion": "with the enrolment / account", "provider": "none", "privacy": "in the export; never marks anything complete"},
    {"name": "Assessments in progress", "model": "learning_assessment_sessions",
     "purpose": "the server-chosen question order, deadline and the learner's autosaved answers for an open attempt",
     "activation": "the learner starts a quiz or module/final assessment",
     "retention": ("autosaved answers are cleared when the attempt is submitted, expires or is abandoned (questions "
                   "changed); the session row (order, times, status) stays"),
     "withdrawal": "-", "deletion": "with the enrolment / account", "provider": "none",
     "privacy": "in the export (the learner's own answers only, never correct answers)"},
    {"name": "Assessment attempts", "model": "learning_assessment_attempts",
     "purpose": "score, pass/fail, points and per-question right/wrong for each submitted attempt (passed and failed)",
     "activation": "the learner submits, or the time limit ends the attempt",
     "retention": "no automatic period; kept when questions are edited (versioned by learning_assessment_versions)",
     "withdrawal": "kept while withdrawn", "deletion": "with the enrolment / account", "provider": "none",
     "privacy": "the learner's chosen answers are never stored; correct answers are never exported"},
    {"name": "Assessment question versions", "model": "learning_assessment_versions",
     "purpose": "the question set an attempt was taken on (course content, including correct answers)",
     "activation": "the first attempt on a new question set", "retention": "no automatic period",
     "withdrawal": "-", "deletion": "not personal data; not deleted with an account", "provider": "none",
     "privacy": "staff-only; never in a learner export"},
    {"name": "Assignment drafts, submissions and revisions", "model": "learning_assignment_submissions",
     "purpose": "the learner's written work (text only), each revision, status", "activation": "the learner saves or submits",
     "retention": "no automatic period (drafts included)", "withdrawal": "kept while withdrawn",
     "deletion": "with the enrolment / account", "provider": "none", "privacy": "in the export (without reviewer id)"},
    {"name": "Instructor feedback", "model": "learning_assignment_submissions.feedback / reviewed_at / reviewer_id",
     "purpose": "the reviewer's written feedback and decision", "activation": "staff review a submission",
     "retention": "no automatic period (kept with the submission)", "withdrawal": "-",
     "deletion": "with the learner's account; a deleted staff account is unlinked (SET NULL)", "provider": "none",
     "privacy": "feedback is exported to the learner; the reviewer's identity is not"},
    {"name": "Certificates", "model": "learning_certificates",
     "purpose": "verifiable completion record with the issued name snapshot", "activation": "the learner completes a course",
     "retention": "no automatic period; staff can revoke", "withdrawal": "the learner chooses full name or initials on verification",
     "deletion": "deleted with the account; public verification then shows not found", "provider": "none",
     "privacy": "public verification shows name or initials, course and dates only"},
    {"name": "Protected course materials", "model": "learning_materials (files outside the public media folder)",
     "purpose": "course files and uploaded audio", "activation": "staff upload",
     "retention": "until staff delete; deletion is refused while a lesson still references the file",
     "withdrawal": "-", "deletion": "not personal data; the uploader link is removed if a staff account is deleted",
     "provider": "none", "privacy": "served only through short-lived, re-checked links"},
    {"name": "Material access links", "model": "learning_material_tokens (hashes only)",
     "purpose": "authorise one download or one audio stream", "activation": "an enrolled learner opens a file or plays audio",
     "retention": "expire after 10/30 minutes; deleted 30 days after expiry by the daily maintenance job",
     "withdrawal": "-", "deletion": "with the account", "provider": "none", "privacy": "the raw secret is never stored"},
    {"name": "Course purchases and entitlements", "model": "resource_purchases (learning_program_id) and resource_payments",
     "purpose": "proof of ownership of a paid course and the payment record",
     "activation": "a learner or guest pays through Paystack",
     "retention": "payment records at least 6 years; the purchase (entitlement) is never deleted by age",
     "withdrawal": "refunds are recorded by staff; access from that purchase ends, learning progress stays",
     "deletion": "kept and detached from the account (SET NULL); guest purchases only via a verified privacy request",
     "provider": "Paystack (payment processor); SMTP provider for receipts", "privacy": "in the export"},
    {"name": "Guest purchase recovery links", "model": "purchase_access_tokens (hashes only)",
     "purpose": "emailed access, activation and recovery links", "activation": "a purchase confirmation or recovery request",
     "retention": "expire (30 days by default); deleted 30 days after expiry", "withdrawal": "-",
     "deletion": "stop working once the purchase is claimed into an account", "provider": "SMTP provider (delivery)",
     "privacy": "the secret is in the URL fragment and request bodies only"},
    {"name": "Account privacy workflows", "model": "privacy_requests; users.deletion_requested_at",
     "purpose": "data export, account deletion with a grace period, manual privacy requests",
     "activation": "the member asks in Account \u2192 Privacy & data, or staff log a request",
     "retention": "requests are kept as the record of what was done (name/email cleared on deletion)",
     "withdrawal": "deletion can be cancelled during the 14-day grace period",
     "deletion": "see FK_TREATMENT in app/services/account_privacy.py", "provider": "none",
     "privacy": "export never includes credentials, token hashes, staff notes or other people's data"},
    {"name": "Newsletter subscription", "model": "newsletter_subscribers (+ events)",
     "purpose": "WSF Weekly, independent of cookie consent", "activation": "unticked box + emailed confirmation (double opt-in)",
     "retention": "kept while subscribed; unsubscribes kept as suppressions", "withdrawal": "unsubscribe link in every newsletter",
     "deletion": "not linked to the account; removed by a privacy request", "provider": "the external sending service staff choose",
     "privacy": "a cookie choice never subscribes or unsubscribes anyone"},
    {"name": "Cookie-consent records (members)", "model": "consent_records",
     "purpose": "proof of a signed-in member's cookie choice", "activation": "a signed-in member makes a choice",
     "retention": "2 years after account deletion", "withdrawal": "a new choice adds a new record",
     "deletion": "unlinked at account deletion, then deleted after 2 years", "provider": "none", "privacy": "in the export"},
    # Batch D (partner commerce, discounts, affiliates, sponsorships). Every
    # feature below is off until its activation flag is turned on. No
    # retention period is invented: where none is approved, this says so.
    {"name": "Partner organizations and members", "model": "partner_profiles; partner_members",
     "purpose": "which organizations publish or sell courses with WSF and which accounts act for them",
     "activation": "staff create a partner record and add members",
     "retention": "no automatic period; financial-record retention is an owner/legal decision (O26)", "withdrawal": "staff end a membership or suspend the partner",
     "deletion": "a member's link ends with her account; staff references are detached (SET NULL)",
     "provider": "none", "privacy": "a member's own memberships are in the export"},
    {"name": "Partner agreements", "model": "partner_agreements",
     "purpose": "the approved, versioned commercial terms a partner sale is calculated from",
     "activation": "staff record and approve an agreement (partnerCheckout must also be on to sell)",
     "retention": "no automatic period; financial-record retention is an owner/legal decision (O26)", "withdrawal": "a new version supersedes the old one; activated terms are never edited",
     "deletion": "kept; staff references detached", "provider": "none", "privacy": "staff only"},
    {"name": "Partner sales and refunds", "model": "partner_sales; sale_adjustments",
     "purpose": "the earnings split of each verified partner sale, its refunds and chargebacks, and how much of it "
                "has been settled",
     "activation": "a verified payment for a partner course (partnerCheckout on)",
     "retention": "no automatic period; financial-record retention is an owner/legal decision (O26)", "withdrawal": "sale snapshots are never edited; refunds and chargebacks are added records",
     "deletion": "kept; buyer and staff references detached", "provider": "Paystack (payment processor)",
     "privacy": "partners see aggregate sales only, never buyer identities"},
    {"name": "Settlements", "model": "settlements",
     "purpose": "manual payments to partners and affiliates (and recoveries from them) recorded by finance staff "
                "with the external payment reference",
     "activation": "finance staff record a settlement (partnerPayouts or affiliatePayouts on)",
     "retention": "no automatic period; financial-record retention is an owner/legal decision (O26)", "withdrawal": "append-only: a mistake is corrected by a new record, never deleted",
     "deletion": "kept; staff references detached", "provider": "the bank or service finance staff pay through, outside WSF",
     "privacy": "no bank account credentials are stored"},
    {"name": "Discount codes and redemptions", "model": "discount_codes; discount_code_targets; discount_code_accounts; "
     "discount_redemptions", "purpose": "approved discounts and the record of each use",
     "activation": "staff create a code (discountCodes on) and a buyer applies it",
     "retention": "no automatic period; financial-record retention is an owner/legal decision (O26)", "withdrawal": "staff disable a code; past uses stay",
     "deletion": "account-specific eligibility deleted; a use is kept and unlinked (SET NULL)",
     "provider": "none", "privacy": "a member's own redemptions are in the export"},
    {"name": "Affiliates, codes and commissions", "model": "affiliates; affiliate_agreements; affiliate_codes; "
     "affiliate_conversions", "purpose": "approved affiliates, their referral codes and the commission each "
     "referred sale earns", "activation": "staff approve an affiliate (affiliateProgram on)",
     "retention": "no automatic period; financial-record retention is an owner/legal decision (O26)", "withdrawal": "an affiliate can be suspended; earned commissions stay on record",
     "deletion": "kept and unlinked from the account (SET NULL)", "provider": "none",
     "privacy": "the affiliate's own profile, codes and conversions are in the export, without buyer identities"},
    {"name": "Programme sponsorships", "model": "program_sponsorships",
     "purpose": "a disclosed sponsor acknowledgement on a course or path, and the aggregate report a sponsor may see",
     "activation": "staff activate a sponsorship",
     "retention": "no automatic period; financial-record retention is an owner/legal decision (O26)", "withdrawal": "staff end or withdraw it, with a reason",
     "deletion": "kept; staff references detached", "provider": "none",
     "privacy": "sponsor reports are aggregate; groups of 1 to 4 learners are suppressed"},
    {"name": "Partner course review history", "model": "learning_program_reviews",
     "purpose": "the staff review trail for partner-submitted course changes",
     "activation": "a partner submits a course for review", "retention": "no automatic period; financial-record retention is an owner/legal decision (O26)",
     "withdrawal": "not applicable", "deletion": "kept; actor references detached", "provider": "none",
     "privacy": "staff and the partner's members"},
)


# Data processing register (Phase 5). One row per processing activity, as
# the code implements it. status: "active" (always on), "conditional"
# (only when configured or chosen), "needs production verification" (the
# code exists; whether it runs as described depends on the live server).
# Facts only: no lawful basis, processor contract or region is asserted
# here; those are owner/legal decisions recorded outside the code.
DATA_PROCESSING_REGISTER = (
    {"activity": "Member accounts", "data": "name, email, password hash, country (optional), roles, sign-in times, "
     "age-confirmation time, Terms/Privacy versions accepted, email-verification time", "purpose": "sign-in and "
     "membership", "retention": "until deletion (14-day grace); unverified new accounts after 30 days; inactive "
     "accounts after 3 years with a 30-day warning", "recipients": "WSF staff with user permissions",
     "status": "active"},
    {"activity": "Sign-in security", "data": "refresh-session records, IP address and browser on sign-in audit "
     "entries, 2FA secrets (encrypted) and recovery-code hashes", "purpose": "account security",
     "retention": "IP/browser cleared after 12 months; sessions end on sign-out or security changes",
     "recipients": "WSF Super Admins", "status": "active"},
    {"activity": "Newsletter", "data": "email, optional name/country/interests, consent trail, confirmation and "
     "suppression events", "purpose": "sending WSF Weekly through an external service staff choose",
     "retention": "kept while subscribed; suppressed addresses kept as suppressions", "recipients": "the external "
     "sending service, only via staff-exported CSV of confirmed subscribers", "status": "conditional"},
    {"activity": "Story submissions", "data": "contributor name, email, story, optional images, permissions "
     "(review, edit, publish, contact, accuracy, media rights), attribution choice, Terms/Privacy versions",
     "purpose": "editorial review and, with permission, publication", "retention": "declined: 12 months; "
     "otherwise until reviewed by staff (not deleted automatically with an account)",
     "recipients": "WSF editorial staff", "status": "active"},
    {"activity": "Contact, nominations, mentorship, community and directory forms", "data": "the details each form "
     "asks for", "purpose": "responding to the request", "retention": "contact enquiries: 24 months; others "
     "until staff remove them", "recipients": "WSF staff with the matching permission", "status": "active"},
    {"activity": "Comments", "data": "comment text, author account, reports, moderation history, a salted IP "
     "hash", "purpose": "discussion and moderation", "retention": "IP hash 90 days; removed comment text "
     "12 months after removal", "recipients": "public (published comments); moderators", "status": "active"},
    {"activity": "Payments and memberships", "data": "payment references, amounts, currency, customer email, "
     "membership periods, purchase entitlements", "purpose": "processing payments and providing access",
     "retention": "payment/accounting records at least 6 years; entitlements not removed by age",
     "recipients": "Paystack (payment processor) when enabled", "status": "conditional"},
    {"activity": "Guest and course purchases", "data": "email, optional name, order number, product or course, amount, "
     "currency, Terms version and time, payment reference, delivery-email status, hashed access links",
     "purpose": "processing the order, delivering the download or course, receipts, activation and purchase recovery",
     "retention": "payment records at least 6 years; the purchase (proof of ownership) is kept with no fixed end; "
     "expired links deleted 30 days after expiry; removal by manually verified privacy request",
     "recipients": "Paystack (payment processor); the configured SMTP provider (confirmation/recovery emails)",
     "status": "conditional"},
    {"activity": "Learning and certificates", "data": "enrolments, lesson progress, certificate snapshot "
     "(name as issued), public name choice (initials by default for new accounts)", "purpose": "courses and "
     "verifiable certificates", "retention": "until the account is deleted", "recipients": "public verification "
     "page shows name (or initials), course and dates only", "status": "active"},
    {"activity": "Analytics", "data": "WSF first-party events; Google Analytics 4 / LinkedIn / Meta only when "
     "configured and consented", "purpose": "understanding site use", "retention": "first-party events 14 months",
     "recipients": "Google, LinkedIn, Meta only when configured and the visitor consents", "status": "conditional"},
    {"activity": "Cookie consent", "data": "consent choices (browser, 12-month expiry); for signed-in members a "
     "server consent record", "purpose": "honouring consent", "retention": "member records 2 years after account "
     "deletion", "recipients": "none", "status": "active"},
    {"activity": "Transactional email", "data": "recipient email and message content", "purpose": "account, "
     "registration and confirmation messages", "retention": "not stored by WSF beyond logs", "recipients": "the "
     "configured SMTP provider", "status": "needs production verification"},
    {"activity": "Backups", "data": "an encrypted copy of the database and media", "purpose": "recovery",
     "retention": "as configured on the server", "recipients": "the off-site backup provider chosen at deployment",
     "status": "needs production verification"},
    {"activity": "Rate limiting", "data": "per-client counters (IP-derived keys)", "purpose": "abuse prevention",
     "retention": "minutes to a day (the limit window)", "recipients": "none (Redis; PostgreSQL fallback)",
     "status": "needs production verification"},
    {"activity": "Partner commerce (Batch D)", "data": "partner organizations and members, versioned agreements, "
     "per-sale earnings splits, refunds, chargebacks and manual settlement records",
     "purpose": "selling partner courses and paying partners what approved agreements say",
     "retention": "no automatic period; financial-record retention is an owner/legal decision (O26)", "recipients": "WSF finance and partnership staff; partners see their own aggregates",
     "status": "conditional"},
    {"activity": "Discounts and affiliates (Batch D)", "data": "discount codes and uses; affiliate profiles, "
     "agreements, codes and commissions (no visit or click tracking)",
     "purpose": "approved promotions and affiliate commission", "retention": "no automatic period; financial-record retention is an owner/legal decision (O26)",
     "recipients": "WSF finance staff; an affiliate sees their own codes and commissions", "status": "conditional"},
    {"activity": "Programme sponsorships (Batch D)", "data": "sponsor, acknowledgement and disclosure text, dates, "
     "aggregate learner counts with small groups suppressed", "purpose": "disclosed sponsored learning",
     "retention": "no automatic period; financial-record retention is an owner/legal decision (O26)", "recipients": "public (the acknowledgement); the sponsor (aggregate report, if permitted)",
     "status": "conditional"},
)


def configurable_status():
    """[(inventory name, configured?)] for integrations switched on by a
    Studio setting. Requires an app context."""
    from app.services.tracking_settings import active_trackers

    from app.services.ad_consent_settings import active_ad_consent

    from app.services.advertising_settings import adsense_live

    active = {**active_trackers(), **({"googleCmp": True} if active_ad_consent() else {}),
              **({"adsense": True} if adsense_live() and active_ad_consent() else {})}
    return [(t["name"], t["configKey"] in active) for t in TECHNOLOGY_INVENTORY if t.get("configKey")]


def _headings(blocks):
    return [b.get("text") for b in (blocks or []) if isinstance(b, dict) and b.get("type") == "heading" and b.get("text")]


def audit_legal_pages():
    rows, highlights, warnings = [], [], []
    for key in LEGAL_PAGE_KEYS:
        page = Page.query.filter_by(key=key).first()
        if page is None:
            highlights.append(f'The "{key}" page does not exist (run `flask seed-pages`, then review its wording).')
            rows.append({"key": key, "exists": False})
            continue
        seo = page.seo or {}
        public = page.status == "published"
        row = {
            "key": key, "exists": True, "title": page.title, "status": page.status,
            "effectiveDate": page.effective_date.isoformat() if page.effective_date else None,
            "lastReviewedAt": page.last_reviewed_at.isoformat() if page.last_reviewed_at else None,
            "blocks": len(page.content or []), "headings": _headings(page.content),
            "seoTitle": bool(seo.get("title")), "seoDescription": bool(seo.get("description")),
            "canonical": seo.get("canonical") or "default", "public": public,
        }
        rows.append(row)
        if not public:
            highlights.append(f'The "{key}" page is {page.status}: it is not publicly available.')
        if not row["effectiveDate"]:
            warnings.append(f'"{key}": no effective date is set.')
        if not row["lastReviewedAt"]:
            warnings.append(f'"{key}": never marked as reviewed.')
        if len(row["headings"]) < 3:
            warnings.append(f'"{key}": only {len(row["headings"])} section heading(s); check it covers what WSF actually does.')
        if not row["seoDescription"]:
            warnings.append(f'"{key}": no SEO description.')
    return {"pages": rows, "highlights": highlights, "warnings": warnings}


# --- implementation facts (Batch 4) --------------------------------------------------------------
# Verified facts about how WSF actually handles personal data, read from code
# and configuration (aggregate counts only, never personal data). Each step
# adds its own section; the policy pages are NOT rewritten from here.


def _newsletter_facts():
    from app.models.newsletter import SUBSCRIBER_STATUSES, NewsletterSubscriber
    from app.services import newsletter as nl
    from app.services.engagement_settings import NEWSLETTER_CHECKBOX_CONSENT_VERSION, NEWSLETTER_CONSENT_VERSION

    counts = {s: NewsletterSubscriber.query.filter_by(status=s).count() for s in SUBSCRIBER_STATUSES}
    return [
        "Newsletter: double opt-in controlled by WSF (unticked checkbox consent, then an emailed confirmation "
        f"link valid {nl.CONFIRMATION_LIFETIME.days} days); only confirmed subscribers are exported.",
        f"Newsletter consent wording versions: form {NEWSLETTER_CONSENT_VERSION}, other forms' checkbox "
        f"{NEWSLETTER_CHECKBOX_CONSENT_VERSION}, legacy reconfirmation {nl.RECONFIRM_CONSENT_VERSION}.",
        "Newsletter subscriber states: " + ", ".join(f"{k}={v}" for k, v in counts.items()) + ".",
        "Newsletter delivery: provider-neutral. WSF does not send newsletters; staff export confirmed subscribers "
        "and record external sends (service name, reference, recipient count). Unsubscribes from an external service "
        "are imported as WSF suppressions (CSV). No sending-provider API is integrated.",
        "Newsletter unsubscribe is authoritative in WSF: suppressed addresses are never reactivated by a signup "
        "alone; only a fresh signup plus a click on its confirmation link.",
    ]


def _email_facts():
    from app.services.email_compliance import MARKETING_WORKFLOWS, postal_address

    address = postal_address()
    return [
        "Email classes: transactional (password reset, sign-in security, event registration, learning enrolment, "
        "newsletter confirmation; no unsubscribe action) and optional (comment reply notifications; opt-in, footer "
        "unsubscribe link + List-Unsubscribe with RFC 8058 one-click). Every email carries the common footer "
        "(organisation name, postal address, Privacy Policy link).",
        ("Email footer postal address: set in Studio." if address else
         "WARNING: email footer postal address is NOT SET (Studio -> Settings -> Site Identity -> Postal address). "
         "Complete it before any newsletter marketing is sent; it is never invented."),
        "Depends on the postal address (Batch C3): " + "; ".join(MARKETING_WORKFLOWS) + ". Transactional email is "
        "never blocked by a missing address; Studio warns at Settings, the newsletter overview, the issue export and "
        "the subscriber export.",
    ]


def _account_facts():
    from app.services.account_privacy import FK_TREATMENT, GRACE_PERIOD

    counts = {}
    for decision, _note in FK_TREATMENT.values():
        counts[decision] = counts.get(decision, 0) + 1
    return [
        "Account self-service: JSON data export (Account -> Privacy & data) and deletion with a "
        f"{GRACE_PERIOD.days}-day grace period (all sessions revoked at request; cancellable by signing in or the "
        "emailed link; purged automatically by the scheduled maintenance job).",
        f"Account deletion treatment of {len(FK_TREATMENT)} references to the account: "
        + ", ".join(f"{k}={v}" for k, v in sorted(counts.items()))
        + ". Payment records are kept and detached; comments become 'Former member' (or are removed on request); "
          "records sent independently of the account (story submissions, newsletter, nominations, contact, mentorship) "
          "are never changed automatically: a manually reviewed privacy request is opened instead; the audit log keeps "
          "actions without the identity link. Email verification requires the link plus the account password and ends "
          "every session.",
        "Privacy requests: Studio log (access, correction, deletion, other) with a 30-day operational target.",
        _signup_age_fact(),
    ]


def _signup_age_fact():
    from app.services.account_policy import get_account_policy

    age = get_account_policy()["minimumAge"]
    return (f"Minimum age at signup: {age} (Studio setting, 16-21). Explicit unticked confirmation "
            f"'I confirm that I am at least {age} years old.'; no date of birth collected; the confirmation time, the "
            "age confirmed and the Terms/Privacy versions in force are stored on the account (null for accounts "
            "created before this rule or by staff).")


def _retention_facts():
    from app.services.retention import FIXED_RULES, RETENTION_RULES, get_retention_settings

    values = get_retention_settings()
    periods = [f"{RETENTION_RULES[k][4]}: {v} {RETENTION_RULES[k][3]}" for k, v in values.items()]
    periods += [f"{label}: {value} days" for value, label in FIXED_RULES.values()]
    return [
        "Retention (daily, logged counts only): " + "; ".join(periods) + ".",
        f"Unverified new accounts: deleted {values['unverifiedAccountDays']} days after registration if the email was "
        "never confirmed. Applies only to accounts registered under the verification-required flow; never to accounts "
        "that predate it, staff, paid accounts or accounts with deletion blockers.",
        "Payments: Circle payments, resource payments and orders are accounting records kept for at least "
        f"{values['paymentRecordYears']} years, then deleted. Circle subscriptions and resource purchases are "
        "entitlements and are never deleted by age; ended subscriptions only lose their provider references. "
        "Automatic deletion is blocked (manual privacy review) for a recurring membership billed outside WSF.",
    ]


# Mirrors frontend src/utils/collectionNotices.js (its test checks each
# placement on the real form); kept here so the audit lists where notices are.
COLLECTION_NOTICE_FORMS = (
    "signup (Terms + Privacy)", "newsletter forms and popup (Privacy)", "contact (Privacy acknowledgement)",
    "comments (Community Guidelines/Terms + Privacy)", "story submission (Privacy + Terms)",
    "event registration (Privacy)", "learning enrolment (Privacy)", "nomination (Privacy)",
    "mentorship application (Privacy)", "community join (Privacy)", "resource download (Privacy)",
    "directory submission (Privacy + Terms)", "partnership enquiry (Privacy)", "advertising enquiry (Privacy)",
)


def _notice_facts():
    return ["Point-of-collection notices with a Privacy Policy link: " + "; ".join(COLLECTION_NOTICE_FORMS) + ". "
            "Forms with an optional newsletter box also say a confirmation link is emailed first."]


def _certificate_facts():
    from app.models.user import User

    initials = User.query.filter_by(certificate_public_name="initials").count()
    return ["Learning certificates: public verification (link/QR) shows the learner's full name or initials only, as the "
            f"learner chooses (default initials for new accounts; accounts that predate the setting keep full name; "
            f"{initials} learner(s) currently show initials). Never email, user id or internal "
            "ids. The issued name snapshot is immutable; the choice is applied at display time. The PDF (owner/staff "
            "only) keeps the full name. Explained on the course page before enrolment; certificates and their public "
            "verification end when the account is deleted (members are told before deleting)."]


FACT_SECTIONS = [("Newsletter", _newsletter_facts), ("Email", _email_facts), ("Account", _account_facts),
                 ("Retention", _retention_facts), ("Notices", _notice_facts), ("Certificates", _certificate_facts)]


def implementation_facts():
    lines = []
    for title, builder in FACT_SECTIONS:
        for line in builder():
            lines.append((title, line))
    return lines
