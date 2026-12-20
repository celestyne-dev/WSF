# AdSense Phase 4: responsive advertisement components and placements

Status: **complete and tested on the development branch, not deployed.** Advertising, Google's consent message (CMP) and live mode all stay off. Test mode stays on. Production publisher and unit IDs are unchanged (unit IDs empty). Waiting for owner approval.

## 1. Implementation summary

Phase 4 adds the ad unit itself, on top of the Phase 3 architecture. Nothing in Phase 3 is duplicated.

| Concern | Where it is decided (unchanged from Phase 3 unless marked) |
|---|---|
| Site switch, emergency switch, publisher ID, test mode, unit IDs | Studio → Settings → Advertising (`advertising_settings.py`) |
| Page, sponsored, editor exclusion ("No advertising on this story"), editorial substance, active Circle membership, purchases | Server eligibility answer (`ad_eligibility.py`, `GET /api/v1/ads/eligibility`) |
| Sensitive and private routes | `isAdSafeLocation` (client), plus `NON_AD_DOCUMENT_PREFIXES` (CSP, new) |
| Consent (WSF banner, GPC, Google CMP) | `adConsentGate` |
| **New:** how an eligible placement renders | `utils/adsense.js`: `resolveAdRender`, the page loader `createAdsenseLoader` |
| **New:** where the in-article units go | `utils/adPlacement.js`: `planInArticleAds` |
| **New:** the unit component | `components/ads/AdPlacement.jsx` (the Phase 3 component, evolved) |

Rendering modes:

- **Test mode (the default):** a **simulated** unit, drawn locally and labelled "Simulated advertisement · Test mode · no request sent to Google".
  - No Google script, no Google request of any kind.
  - The server publishes no IDs and makes no CSP change.
  - Simulated units are visible only to Studio staff on the real site, so placements can be checked there. In a local development build, or a build made with `VITE_AD_SIMULATION=all` (browser tests only, never production), every viewer sees them.
- **Live mode** (advertising on, publisher ID valid, emergency off, test mode off): Google's official ad code.
  - The `adsbygoogle.js?client=…` loader, async, `crossorigin="anonymous"`, carrying the page's CSP nonce, inserted once per page load.
  - One `<ins class="adsbygoogle" data-ad-client data-ad-slot data-ad-format="auto" data-full-width-responsive="false">` per placement.
  - Each unit is filled by exactly one `adsbygoogle.push({})`.

Loader behaviour:

- **Initialisation:** only when the first placement is fully cleared (eligible, consented, live mode, unit ID set). It never runs on ineligible pages, for active Circle members, or before consent.
- **Duplicates:** the loader is a single object per page. An existing tag is reused. Each `<ins>` is pushed at most once, guarded by Google's own `data-adsbygoogle-status` and a WeakSet. A Google TagError is contained.
- **Failure:** a blocked or failed script stays failed for the rest of the page view. There is no retry, no refresh, no timers and no re-push on resize or scroll, so no artificial impressions.
- **Personalisation:** `requestNonPersonalizedAds` is set before the first request, from the consent gate (accepted → 0, rejected or GPC → 1, EU/TCF → left to Google's message). It can only become stricter afterwards. A withdrawal after personalised ads stops all further requests for the page view.
- **Halt:** consent withdrawn, or an eligibility answer saying advertising is switched off, the emergency switch is on or the publisher ID is missing, sets `pauseAdRequests=1` and removes the units. No further unit renders until a full page load. An open tab only halts once it receives that answer (see Limitations: emergency switch).
- **SPA navigation:** each article, slot and viewer gets a fresh `<ins>`. Private pages render nothing.
- **Sign-in and sign-out:** a new eligibility answer is required before anything renders, so there is no flash for members.
- **Already-executed third-party code:** see Limitations.

## 2. Placement specification

| Placement | Rule | Status |
|---|---|---|
| In-article 1 | After the 3rd substantive paragraph (25+ words, the server's threshold). Only between two top-level blocks, so it never splits a heading, quote, table, caption, list or FAQ. It always follows a paragraph, never one that introduces the next block (ends with ":"), and the next block is never interactive (button, CTA, newsletter, related or article card, sponsor block, FAQ). At least 150 words must follow, otherwise there is no unit. | active |
| In-article 2 | Long-form only (1,500+ reading words). The last suitable boundary before the end of the body, which is before the sources list, with at least 600 words between it and in-article 1. | active |
| Sidebar | Desktop only (1280px and wider). Rendered by script, never just hidden, so it is never requested on phones or tablets. It sits in its own grid row under the sticky contents column, so it never sticks and never covers the contents list or "More on WSF". It is aligned with the end of the article, below the fold, away from navigation and membership buttons. In live mode it needs a unit ID. | active, needs a unit ID |
| Listing | Setting kept; never published to the browser, never rendered. | inactive |
| Auto ads, anchor, vignette/interstitial, sticky, full-screen | Not implemented. Only manual units exist. | none |

Design notes:

- A neutral small-caps "Advertisement" label, deliberately not the burgundy editorial eyebrow.
- Hairline rules above and below. No card, button or recommendation styling.
- Reserved `min-height` before fill: 280px on phones, 250px elsewhere. It is never a fixed height, as Google requires for responsive units.
- Unfilled units (`data-ad-status="unfilled"`) collapse entirely, label included, using Google's documented CSS rule plus script.
- The legacy "ad" content block, which the editor cannot create, now renders nothing instead of a dashed placeholder.

## 3. Files changed

Backend:
- `app/services/advertising_settings.py`: `adsense_live()`, `public_advertising_payload()` and `ACTIVE_PLACEMENTS`.
- `app/api/v1/public.py`: public settings use the payload.
- `app/services/security_headers.py`: the AdSense strict policy and the nonce pass, both scoped to live mode on ad-capable documents.
- `app/services/first_paint.py`: the article sidebar wrapper, mirroring React.
- `tests/test_adsense_phase4.py` (new, 22 tests).

Frontend:
- New: `utils/adsense.js`, `utils/adPlacement.js`, `hooks/useMediaQuery.js`.
- Modified: `components/ads/AdPlacement.jsx`, `pages/ArticlePage.jsx`, `components/article/ArticleContent.jsx` (`afterBlock`, legacy `AdSlot` → null), `utils/adEligibility.js` (`mapAdvertising` carries the publisher ID and unit IDs in live mode only, validated), `index.css` (`.wsf-ad`).
- Tests: `utils/adsense.test.js` and `utils/adPlacement.test.js` (new). `utils/adEligibility.test.js` and `utils/consentScope.test.js` were updated deliberately: the Phase 3 rule "no ad code anywhere" became "Google ad code lives only in `utils/adsense.js` and `components/ads/AdPlacement.jsx`, behind every Phase 3 gate".

## 4. Security and privacy assessment

- **CSP.** Google supports the AdSense code only under a *strict* CSP (nonce + `'strict-dynamic'`); it does not support domain allowlists, because its serving domains change (AdSense Help 16283098).
  - **What changes:** only while live mode is on, and only on documents that can show ads (public pages; never `/admin`, `/api`, account, auth, checkout, purchases or newsletter tokens), `script-src` becomes `'nonce-…' 'strict-dynamic' 'unsafe-eval' 'unsafe-inline' https:`. `'unsafe-inline'` and `https:` are ignored by browsers that support nonces, and only serve as fallbacks for old browsers. `frame-src`, `img-src` and `connect-src` gain `https:`. WSF's own bundle tags receive the nonce. JSON data blocks are never rewritten; a regression test covers this.
  - **What does not change:** `object-src 'none'`, `base-uri`, `form-action`, `frame-ancestors 'none'`, `default-src`, `style-src`, the Permissions-Policy (Topics stays off), HSTS and the other headers.
  - **In test mode, off, or emergency:** the CSP is byte-for-byte the Phase 3 policy and no Google request is made. This is verified by backend and browser tests.
  - **Mode:** report-only vs enforce follows the existing `CSP_MODE` setting.
- **Protected viewers and pages** come from the server eligibility answer. Verified in the browser:
  - monthly and yearly members: nothing, with no flash;
  - expired member, free member, purchaser of an unrelated resource: units shown;
  - sponsored, editor-excluded and draft stories: nothing;
  - shop, learning, Circle, login, register, privacy, contact and about: nothing.
- **Consent:**
  - unknown → nothing;
  - rejected or GPC → non-personalised only;
  - accepted → personalised;
  - withdrawn → halt;
  - Google CMP (when enabled later) → Google's TCF signals decide for EU visitors.
- **Publisher ID** is never hardcoded (a test enforces this). It reaches the browser only in live mode, via public settings, validated as `ca-pub-` plus 16 digits. Unit IDs must be 8–12 digits.

## 5. Performance

Local fixture with the production build, headless Chromium:

| Measure | Ads off | Simulated units on |
|---|---|---|
| CLS, 390px (long story) | 0.0000 | 0.0000 |
| CLS, 1440px | 0.0000 | 0.0000 |
| Long tasks over 50ms, 390px / 1440px | 6 / 6 ms | 24 / 0 ms |
| First contentful paint, 390px / 1440px | 328 / 204 ms | 224 / 228 ms (run-to-run noise) |

- **Bundle:** entry chunk +6.1 KB raw / **+2.4 KB gzip**; CSS +1.4 KB raw / +0.3 KB gzip. The Google URL appears in one chunk only.
- **Duplicate requests:** one loader request across SPA navigation between two stories; 3+2+3 pushes for 3+2+3 units; zero TagErrors.
- **Ad service unavailable** (loader blocked): one attempt, no retry, units removed, article fully readable, no page errors.
- **Not measurable locally:** real creative weight, real CLS from responsive fills, and Google's own main-thread cost. These need measuring on production in a supervised live test (Phase 5).

## 6. Test results

- Backend: `tests/test_adsense_phase4.py` 22 passed. Affected suites (security headers, SPA shell, first paint, ad eligibility, advertising settings, ad consent, article exclusion, tracking): 195 passed. Full suite at the deploy target `dcad20e` (4,846 tests collected): **4,845 passed, 1 failed**. (The earlier figure for `98c2cf1` was misreported as 4,846 passed; that run was also 4,845 passed, 1 failed.) The entire suite therefore did **not** pass. The failure is `test_opportunities.py::test_event_create_with_speakers_and_sponsors`. It fails identically on the production baseline `09e74f7` (reproduced on a clean checkout: `assert 0 == 1` on the upcoming-events listing). Its fixed event date, 14 December 2026, is now in the past, so the upcoming list is empty. It is date-dependent, unrelated to advertising, and left unchanged in this release. A one-line, test-only correction (a date 30 days after today) has been proposed separately; with it, `tests/test_opportunities.py` passes 7/7.
- Frontend: 511/511 node tests (`node --test`); oxlint exit 0, no new warnings; production build OK.
- Browser (`fp/p4_e2e.js`, local fixture, fictional data): **87/87**. Covers:
  - six widths (360, 390, 768, 1024, 1440, 1920);
  - simulated and stubbed-live modes;
  - all consent states;
  - members, purchasers, expired;
  - sponsored, excluded and draft stories;
  - private and commercial pages;
  - SPA navigation, login/logout;
  - script failure, unfilled units, duplicate-init;
  - emergency switch, restore;
  - "no request left this machine".
- Browser, navigation and emergency (`fp/p4_nav_e2e.js`, same fixture, live mode against a local stub of Google's loader): **33/33**.
  - From an eligible story with three live units, client-side navigation to these pages rendered no ad element and sent no new ad request: `/account`, `/account/purchases`, `/checkout/circle`, `/purchases`, `/recover-purchases`, `/circle`, `/learning`, `/shop`, a resource page, `/login`, `/register`, `/admin`, an editor-excluded story, a sponsored story, a draft and a URL with a token. No eligibility question was asked for any private page. Full page loads of protected and excluded pages never requested Google's loader.
  - Emergency switch in an open tab, step by step:
    - the units already delivered stay, and WSF sends nothing new;
    - within about 60 seconds, a story with a cached "eligible" answer can still request units (observed: 3);
    - the first fresh answer removes the units and sets `pauseAdRequests=1`;
    - from then on there is no request for the rest of the session, even on cached stories;
    - a reader idle on one page triggers nothing until the next check (tab refocus), which then removes the units;
    - a new page load sends nothing to Google and has the normal CSP.

## 7. Limitations

- **Google documentation** was reviewed through search excerpts: support.google.com is not reachable from the development container.
- **No test parameter for display units.** Google documents `adtest` for search ads only, so WSF never relies on it. Test mode simply makes no request. Simulated units are WSF drawings, not Google previews. Real behaviour (creative sizes, fill rate, consent interplay) can only be observed in live mode.
- **Already-executed scripts.** Once Google's script has run in a tab, it cannot be unloaded. The emergency switch and consent withdrawal stop *further* requests (`pauseAdRequests`) and remove WSF's units, but Google code already in memory stays until the next full page load.
- **Emergency switch: not instantaneous.** Saving the switch (or switching advertising off) changes what the server answers from the very next request; there is no server-side settings cache. What a reader sees depends on where they are:
  - **New page loads** (any full load after the save): the page carries no advertising settings, Google's script is never requested, and the CSP is the normal policy. This is the only case that takes effect at once.
  - **Browser tabs already open:** public settings are read once, at the page load, and are not refreshed in the tab. The tab learns about the switch from its next eligibility answer from the server. Answers are cached in the browser for up to about 60 seconds per page and viewer, so a story whose "eligible" answer was cached before the switch can still render and request its units (browser test `p4_nav_e2e.js`, step (b)). A story with no cached answer asks the server and gets the "off" answer straight away. The 60 seconds is a cache lifetime, **not a guaranteed shutdown deadline**: a tab does not check again on its own when the cache expires, so an idle browser tab may keep its current advertising state until a new eligibility check occurs (navigation, refocusing the tab, or a reload).
  - **Once the tab receives the off answer** (on navigation to a story, or when the tab returns to the foreground after the cache has expired): WSF removes its units, sets `pauseAdRequests=1` and requests no further units for the rest of that page session, even for stories with a cached "eligible" answer.
  - **A reader who stays idle on one page:** nothing is refreshed and WSF sends no new request; the units already delivered stay visible until the reader navigates, refocuses the tab or reloads.
  - **Third-party JavaScript already loaded** (Google's script and the creatives it has delivered) cannot reliably be unloaded from a tab. WSF stops initiating requests; it cannot recall code or content Google has already delivered. Only a full page load clears it.
- **Strict CSP is broader by design.** Under the live-mode policy, scripts loaded by trusted (nonced) scripts are allowed (`'strict-dynamic'`). That is Google's requirement. It should be rehearsed in report-only mode before enforcing.
- **Consent withdrawal** after personalised ads ends ads for that page view. A new page load serves non-personalised ads.
- **Staff see real ads in live mode.** Once test mode is off, Studio staff are served real ads like anyone else (the simulation is for test mode only). Nobody on the WSF team should click them.
- **Sidebar placement.** The sidebar unit is aligned with the end of the article, so it is seen less often. This was chosen over any position near the TOC, navigation or membership buttons.

## 8. Production deployment and rollback requirements

- **Change set:** three commits (`98c2cf1`, `1bd8bc2`, `dcad20e`), 19 files; deploy target `dcad20e`. No migration, no dependency change, no new environment variable. Database revision stays `e2a4c6e8f0b1`.
- **Deployment steps:** the usual verified script (owner-run).
  1. Pull the commit.
  2. Restart the backend.
  3. Build the frontend **without** `VITE_AD_SIMULATION`.
  4. Swap `dist` atomically, keeping old assets.
  5. Verify the following, all with advertising still off:
     - public routes return 200;
     - `/api/v1/site/settings` has no `advertising` key;
     - story CSP is unchanged (no `strict-dynamic`);
     - no `googlesyndication` request on a story;
     - Studio shows the simulated units on a story when advertising is switched on with test mode kept on (optional, staff-only check).
- **Required improvement before live advertising (not part of `dcad20e`):** reliable emergency shutdown for open tabs. Today an open tab only stops when it makes a new eligibility check, so the emergency switch has no guaranteed deadline for tabs that stay open and idle. This must be designed, tested and deployed as a separate change before test mode is switched off.
- **Activation (separate, later, owner-approved):**
  0. Prerequisite: the open-tab emergency shutdown improvement above is deployed and verified.
  1. Create the units (section 11).
  2. Enter the unit IDs.
  3. Rehearse the strict CSP in report-only mode.
  4. Switch test mode off only under supervision.
- **Rollback:**
  - No deploy needed: Studio emergency switch, or advertising off. New page loads stop at once; open tabs stop only when they make a new eligibility check (no guaranteed deadline: an idle tab may keep its current state), and already-delivered third-party code stays until the next full page load (see Limitations).
  - Code: restore the previous `dist` and checkout `09e74f7` (no database change to undo).

## 9. Creating the responsive ad units in AdSense (later, when approved)

1. AdSense → **Ads → By ad unit → Display ads**.
2. Create three units, each **Responsive** (square/horizontal/vertical left automatic):
   - "WSF in-article 1"
   - "WSF in-article 2"
   - "WSF sidebar"

   Do not use auto ads, anchor or vignette formats.
3. For each unit, copy only the numeric **data-ad-slot** value (8–12 digits) from the code Google shows. Do not paste Google's code anywhere: WSF renders it.
4. Studio → Settings → Advertising: enter the three numbers in the in-article 1, in-article 2 and sidebar fields. Leave "Listing" empty. Keep **test mode on**, then save.
5. Check a long story as a Studio user: three simulated units appear (sidebar on wide screens only).
6. Switching test mode off is a separate, supervised step. Never click the live ads.
