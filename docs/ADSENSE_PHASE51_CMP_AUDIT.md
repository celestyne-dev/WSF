# AdSense Phase 5.1: Google consent message (CMP) integration audit

Status: **corrections made and tested on the development branch; not deployed.** Advertising stays off. No setting, migration or dependency changed. Baseline: production commit `305e71624741f7d2927a9bc5bd3999a34aa652f2`.

**Simulated vs real.** Every browser test below replaces Google's service with a **local stub**. Google's real tag (`fundingchoicesmessages.google.com`) cannot be reached from the development environment, and Google serves messages only for the registered site anyway. Statements about Google's real behaviour are labelled **(real service: unverified)** and come with a production diagnostic (section 8).

## 1. Lifecycle (as implemented)

1. **Server.** `active_ad_consent()` returns `{provider, publisherId}` only while "Google's consent message" is on in Studio and a publisher ID is saved. It does **not** look at the advertising master switch, test mode or the emergency switch. Public settings carry `adConsent` and the HTML document's CSP gains the message hosts (section 4).
2. **Browser.** `AdConsentManager` runs in the public layout, independently of WSF's banner and of any choice. It loads `https://fundingchoicesmessages.google.com/i/<pub-id>?ers=1` once per page load, plus the `googlefcPresent` signal frame. That is the same URL and the same frame as the snippet AdSense shows. It never runs on secret-bearing pages, in Studio, or (since 5.1) for a visit that began on one of those.
3. **Google's tag** decides the region, renders the European (TCF) or US message, and publishes `__tcfapi` and `__gpp`. WSF only **reads** them.
4. **Advertising** still needs every gate: server eligibility, a positive WSF choice, Google's signals, live mode, and the open-page status check. With advertising off, Google's message loads but no ad code, eligibility or status request is ever made (browser test, section 6).

## 2. Findings on the observed production issues

| Observation | Finding | Evidence |
|---|---|---|
| CSP violations "report-only" | **Not the cause of the missing interface.** Production sends `Content-Security-Policy-Report-Only` (the `CSP_MODE` default), and nginx adds no CSP (`deploy/nginx/*.example`). A report-only policy never blocks anything. | `security_headers.csp_header_name`, `config.py` |
| `fonts.googleapis.com` → style-src, external fonts → font-src | **Google's message requesting its fonts.** WSF self-hosts Fraunces and Inter (`src/fonts.css`) and references no Google Fonts host anywhere in the frontend or backend. | `grep` of both trees: no match |
| `lh3.googleusercontent.com` → img-src | **The logo uploaded in the AdSense message editor**, loaded by Google's message. WSF never requests this host. | same |
| `web_iab_us_states_wall_executable` | Google's own module for the US states message was downloaded and executed: the tag ran and chose a message. | console text reported by the owner |
| "Tracking Prevention blocked access to storage" | A browser protection (Microsoft Edge's wording) restricting storage for a Google context. WSF must not and does not work around it. When Google's signals do not arrive, WSF fails closed (no ads). | browser message |
| WSF banner shown, Google UI not seen | **Cause not establishable without Google's real service.** Google's code loaded and fetched its fonts and logo, which suggests it began building a message. Nothing in WSF hides, removes or covers it: no global CSS targets Google's nodes; React renders only into `#root`; WSF uses no `inert` and no top-layer dialog for the banner; the banner's z-index (60, or 70 for the WSF dialog) is far below Google's overlay. Remaining candidates, all Google- or browser-side: (a) the browser's tracking protection affecting Google's message (compare Chrome or Firefox in a fresh profile); (b) the US message is a **link** ("Do Not Sell or Share…"), not a dialog, so it can be mistaken for "nothing shown"; (c) site or message status in AdSense, including pending site approval (section 5). Section 8 has the console checks that tell these apart. | code audit; simulated tests |

**WSF-side defects found and fixed** (cause established):

1. **The two consent interfaces could compete.** While Google's European dialog was open, WSF's banner stayed on screen beneath it, so there were two prompts at once. On mobile both sit at the bottom.
2. **Focus could land behind Google's dialog.** "Google advertising choices" opened Google's dialog and *then* closed WSF's dialog. Closing returns focus to the page, which pulled keyboard focus out of Google's dialog. Reproduced in the simulated test (focus ended on WSF's footer button).
3. **The message hosts were missing from the CSP.** They will be blocked as soon as `CSP_MODE=enforce` is set; today they are noise in the reports.
4. **Message hosts applied on protected documents.** The CMP origins were added to every HTML document, including Studio, checkout and purchase-access pages, where the tag never loads.

## 3. Corrections

| File | Change |
|---|---|
| `backend/app/services/security_headers.py` | Message hosts added only while the consent message is on: `style-src https://fonts.googleapis.com`, `font-src https://fonts.gstatic.com`, `img-src https://lh3.googleusercontent.com` (existing `fundingchoicesmessages.google.com` entries kept). New `consent_message_document(path)`: Studio, `/api` and the secret-bearing prefixes (a mirror of the frontend's `sensitivePaths.js`, kept in step by a test) keep the stricter policy. No wildcard, no `'unsafe-inline'`, no `https:`. |
| `frontend/src/utils/adConsent.js` | `consentMessageDocument()` and `INITIAL_DOCUMENT_PATH` (same rule as the server). `messageVisible` from the IAB TCF `eventStatus` (`cmpuishown` means shown; `useractioncomplete` or `tcloaded` means not shown). |
| `frontend/src/components/consent/AdConsentManager.jsx` | Loads Google's tag only when the **first document** and the current page both allow it. The first document's CSP governs the whole single-page visit. |
| `frontend/src/components/consent/CookieConsent.jsx` | WSF's banner waits while Google's European dialog is on screen, and returns when Google reports it closed. Each choice stays independent. "Google advertising choices" closes WSF's dialog first, then opens Google's. |
| Tests | `backend/tests/test_cmp_csp_phase51.py` (new, 6 tests); `frontend/src/utils/adConsent.test.js` (3 new tests) |

**Deliberately not done:**
- GPP `cmpDisplayStatus` is not used to hide WSF's banner. Google's US link may count as "visible" all the time, which would hide WSF's banner indefinitely.
- No `'unsafe-inline'` for styles. If Google's message injects inline styles, an enforced CSP would report or block them. Check the report summary before enforcing (section 8).
- No other Google host was added; none was reported.

## 4. CSP, with the consent message on (public documents only)

| Directive | Added for the consent message | Basis |
|---|---|---|
| script-src, connect-src, frame-src, img-src | `https://fundingchoicesmessages.google.com` | Google's tag origin (Phase 2) |
| style-src | `https://fonts.googleapis.com` | Reported by production browsers; Google's Fonts host for stylesheets |
| font-src | `https://fonts.gstatic.com` | Reported by production browsers ("external fonts"); Google's Fonts host for font files. Confirm the exact host with the report summary. |
| img-src | `https://lh3.googleusercontent.com` | Reported by production browsers; the uploaded message logo |

The consent message off, or Studio, `/api`, `/checkout/…`, `/purchases/access`, `/recover-purchases`, `/reset-password`, `/verify-email`, `/newsletter/confirm|unsubscribe`, `/account/deletion/cancel`: **none of these hosts** (tested). The live AdSense strict script policy is unchanged and coexists (tested).

## 5. Pending AdSense site approval

Google's help pages do not say, in anything reachable from here, whether messages are delivered while a site is pending approval. Observed facts: Google's tag returned executable message code for the site. Community reports describe a tag that answers HTTP 204 (no code at all) when a message is not served, which is not the case here. **(real service: unverified.)** Check in AdSense: Sites shows the site's status; Privacy & messaging shows each message as Published and lists this site. If the problem persists while everything is Published, open a support case with the console output from section 8.

## 6. Tests

| Suite | Result |
|---|---|
| Frontend `node --test` | **556/556** (553 plus 3 new) |
| oxlint | exit 0, 65 pre-existing warnings, none in changed files |
| Production build | OK |
| Backend targeted (same 32 files as Phase 5, plus `test_cmp_csp_phase51.py`) | 837 passed across 4 parallel shards; 5 tests errored with Postgres "out of shared memory" (max_locks_per_transaction) during table teardown, caused by running shards in parallel on one server (one cascaded into a duplicate-key failure). The affected files (`test_spa_shell`, `test_ad_eligibility`, `test_first_paint`, `test_legal_audit`, `test_cmp_csp_phase51`, `test_security_headers`) re-run on their own: **144/144 passed**. |
| Browser `p51_e2e` (new, **simulated Google**) | **23/23** (details below) |
| Browser `p5_e2e` (consent, opt-outs, GPC, unavailable and failed signals, blocked script, withdrawal, Circle, premium) | **63/63 passed** (simulated Google tag) |

`p51_e2e` checks:
- real CSP headers per document;
- with advertising off, the tag loads on a direct article load with no ad, eligibility or status traffic;
- `?fc=alwaysshow&fctype=gdpr|usnat|ccpa`: no redirect, and the query reaches the tag unchanged;
- Google's dialog open (desktop and 390 px): WSF banner hidden, Google's overlay owns the viewport, WSF banner returns after Google's answer, no horizontal scroll;
- "Google advertising choices": focus inside Google's dialog;
- a visit starting at `/checkout/circle` never loads the tag; story → SPA → checkout → back loads it once.

Run against the **old** `CookieConsent.jsx`, the same suite fails 3 checks: banner stacking at desktop and mobile, and focus (it ended on WSF's footer button). Screenshots are in the scratchpad (`p51shots/`).

**Not tested:** Google's real tag, real messages, real regions, Edge tracking prevention against the real tag, and the full backend suite.

## 7. Boundaries respected

- Advertising, Auto ads and test mode untouched.
- No privacy protection disabled or bypassed.
- Circle and paid-content rules, emergency shutdown and fail-closed gates unchanged (re-tested).
- No payment, price, checkout, course, resource or commerce change; Think Positive Always and Reflect on God's Word untouched.
- No publisher ID in source.
- No deployment.

## 8. Production diagnostics (read only)

On the VPS:

```bash
curl -sI 'https://womenshapingfutures.org/?fc=alwaysshow&fctype=gdpr' | grep -iE '^HTTP|^location|^content-security-policy' | cut -c1-200
```

```bash
curl -s https://womenshapingfutures.org/api/v1/public/settings | python3 -c "import sys,json; d=json.load(sys.stdin)['data']; print('consent message on:', 'adConsent' in d, '| advertising on:', 'advertising' in d)"
```

```bash
cd /var/www/womenshapingfutures/backend && sudo -u womenshapingfutures .venv/bin/flask --app run:app csp-report-summary --days 3 | grep -iE 'mode|google|gstatic|inline|eval' | head -40
```

In the browser, on a story with `?fc=alwaysshow&fctype=gdpr`, in a fresh private window of **Chrome or Firefox** (then repeat in Edge), with DevTools open:

1. Network: filter `fundingchoices`. Record the status and size of `/i/pub-…?ers=1` (200 with code, or 204), and the later requests.
2. Console:
   - `document.querySelectorAll('[class*="fc-"]').length` shows whether Google built message nodes;
   - `getComputedStyle(document.querySelector('.fc-consent-root') || document.body).display` shows whether they are hidden.
3. Console: `__tcfapi('ping', 2, console.log)`; record `cmpLoaded`, `gdprApplies` and `displayStatus`.
4. Console: `__gpp('ping', console.log)`; record `cmpStatus`, `cmpDisplayStatus`, `signalStatus` and `applicableSections`.
5. Copy the full text of the `web_iab_us_states_wall_executable` console line. If it is an error or warning, it names Google's reason.
6. For the US preview (`fctype=usnat`): look for Google's "Do Not Sell or Share My Personal Information" link on the page. It is a link, not a dialog.

If Chrome or Firefox show Google's dialog and Edge does not, the cause is Edge's tracking prevention: a visitor-side choice that WSF respects (no ads for them, fail closed). If no browser shows it while `fc-` nodes are absent, the cause is on Google's side (message or site status in AdSense).
