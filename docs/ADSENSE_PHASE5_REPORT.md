# AdSense Phase 5: global consent, US privacy opt-outs and advertising privacy hardening

Status: **complete and tested on the development branch, not deployed.** No setting was changed. Advertising stays off, the emergency switch off, test mode on, all four unit IDs empty, Google's consent message (CMP) off and Auto ads unused. No migration, no dependency change. Production baseline: `dcad20edfb7abf9e69824f5d1dc28afb0e5e4769`, database revision `e2a4c6e8f0b1`.

## 1. Sources consulted

Google's help and developer pages (`support.google.com`, `developers.google.com`) **cannot be reached from the development environment** (DNS refused). Google's statements below come from search-engine extracts of those pages. They must be re-read on the live pages before activation (section 9). The IAB specifications were read in full from the IAB Tech Lab's public repository (`InteractiveAdvertisingBureau/Global-Privacy-Platform`, `main`, December 2026).

| Fact | Source | How verified |
|---|---|---|
| One Privacy & messaging tag serves every published message (European regulations and US state regulations). Its JavaScript API has a `googlefc.usstatesoptout` namespace with `overrideDnsLink` and `openConfirmationDialog` (the latter works only when the default link is overridden). Later changes are read through `__gpp`. `googlefc.ccpa` is legacy. | Privacy & Messaging JavaScript API (`developers.google.com/funding-choices/fc-api-docs`) | search extract |
| The US message shows a "Do Not Sell or Share My Personal Information" link. Opting out there sets `SaleOptOut`, `SharingOptOut` and `TargetedAdvertisingOptOut` in GPP; US National covers every state except Florida, which has its own section. | AdSense Help "About US state regulations messages" (10961479), "Supporting the IAB's Global Privacy Platform" (14126816) | search extract |
| AdSense reads GPP (US National, CA, CO, CT, FL, VA) and turns on restricted data processing (RDP) on a sale, sharing or targeted-advertising opt-out. For users in applicable states Google receives Global Privacy Control directly and triggers RDP. GPP is not required by Google. | AdSense Help 14126816, "Restricted data processing settings" (14182916) | search extract |
| A Google-certified, TCF-integrated CMP is required in the EEA and the UK (from 16 January 2024) and in Switzerland (from 31 July 2024). Without one, traffic is limited to non-personalised or limited ads. | AdSense Help 13554116, 13554020 | search extract |
| GPP CMP API 1.1: `ping`, `addEventListener` (every event carries the full `pingData`), `signalStatus` "not ready" or "ready", `cmpStatus` "error", `applicableSections` (`[-1]` = none), `supportedAPIs` ("7:usnat"), `parsedSections` (an array of sub-section objects per prefix). | IAB `Core/CMP API Specification.md` | read in full |
| US National section ID 7 (`usnat`). v1/v2 opt-out fields `SaleOptOut`, `SharingOptOut`, `TargetedAdvertisingOptOut`: 0 = not applicable, 1 = opted out, 2 = did not opt out. GPC sub-section `Gpc`. **v3 (November 2026, Fifth Amended MSPA)** replaces them with `MspaOptOut` (same coding). Florida (`usfl`) and state sections use the same coding. `uspv1` is deprecated. | IAB `Sections/US-National/*`, `Sections/US-States/*`, `Sections/Section Information.md` (v2 read from git history) | read in full |

## 2. Audit of the existing consent architecture (Task 1)

| Area | Finding | Action |
|---|---|---|
| Google CMP loading | Correct. One fixed tag URL built from the saved publisher ID. Loaded only while switched on, never on sensitive paths. Presence frame created without an inline script; CSP origins added only while on. | Kept. |
| IAB TCF | Correct. Read-only `addEventListener`; only `gdprApplies` is used; unsuccessful or unexpected answers are ignored, so the gate stays closed. | Kept. |
| **GPP / Google-managed US message** | **Gap.** The same tag already serves the US message and writes GPP (nothing to change for the message itself). But **WSF never read GPP**. A US visitor with WSF Marketing on who then opted out through Google's link still got Consent Mode `granted` and `requestNonPersonalizedAds=0` from WSF. Google documents that it applies RDP from GPP; whether WSF's contradicting signals are overridden is **not documented**. | **Corrected:** WSF reads GPP and an opt-out withholds advertising (section 3). |
| **gdprApplies false** | **Gap.** Treated as "WSF's own choice decides" with nothing else to check: effectively blanket permission once Marketing was on. | **Corrected:** with the CMP on, a known US state answer is also required. |
| WSF cookie preferences | Correct. Versioned, expire after 12 months, unknown means no. | Kept. |
| Global Privacy Control | Correct for trackers (Marketing locked off). For advertising it produced non-personalised ads, not none. | **Hardened:** GPC withholds advertising everywhere. |
| Consent Mode v2 | Correct defaults (all denied). Non-TCF `granted` did not consider US opt-outs. | **Corrected** (`adSignals`). |
| Marketing refused (outside TCF) | Produced non-personalised ads (`requestNonPersonalizedAds=1`), so "Reject all" did not reject advertising. | **Hardened:** no ad request at all. WSF itself never asks for non-personalised or restricted ads. |
| Live ads without the CMP | Possible: live units rendered with the CMP off, although Google requires a certified CMP in the EEA, UK and Switzerland and WSF cannot otherwise tell where a visitor is. | **Hardened:** live units need the CMP (`cmp_required`); simulations do not. |
| Advertising eligibility (server) | Correct and unchanged: switches, page kind, content, membership, purchases. | Kept, not touched. |
| Withdrawal | Units removed and `pauseAdRequests` set only when the decision became "undecided". | **Hardened:** any non-positive consent answer after Google's script started halts requests for the page view (Marketing withdrawn, GPC, US opt-out, GPP re-processing, CMP failure). |
| SPA navigation, refresh, persistence | Correct (one loader per page load, store keyed by viewer and page, first-party record persisted). | Kept; re-tested. |
| CSP | Correct and unchanged. GPP needs no new origin: Google's tag runs from the existing `fundingchoicesmessages.google.com` origin. | Kept. |
| Sensitive routes | Correct (`isAdSafeLocation`, server page kinds, CMP never loads on sensitive paths). | Kept; re-tested. |
| Studio wording | Outdated: "no visible effect in this release", and "test ads … no impressions" (test mode actually contacts nobody). | **Corrected** (section 5). |
| Legal inventory | Outdated: Google Privacy & messaging described as TCF only, and **AdSense itself was not listed** at all. | **Corrected** (section 6). |

## 3. US privacy integration (Task 2): what WSF does now

- **No second consent system.** Google's tag shows the messages; WSF's banner keeps its own categories. WSF only **reads** Google's signals: `__tcfapi` and `__gpp`, through `addEventListener` and nothing else. WSF never writes, encodes or edits a TCF or GPP string, and never calls `__uspapi` or uses `uspv1`.
- `usPrivacyFromGpp(pingData)` (`utils/adConsent.js`) returns one of:

  | Answer | When |
  |---|---|
  | `pending` | `signalStatus` is "not ready" (still loading, or processing a change) |
  | `unavailable` | No GPP API within about 10 s; `cmpStatus` "error"; a GPP 1.0 shape; placeholder or undeclared section IDs; a US section in force but missing or unreadable; values outside the specification; anything that throws |
  | `not_applicable` | `applicableSections` is `[-1]`, or only non-US sections apply |
  | `not_opted_out` | A US section is in force and every opt-out field is 0 or 2 |
  | `opted_out` | Any of `SaleOptOut`, `SharingOptOut`, `TargetedAdvertisingOptOut`, `MspaOptOut` equals 1, or the GPC sub-section is true |

  Both US National v1/v2 and v3 are handled, as are Florida and the state sections.
- **Gate** (`adConsentGate`, `utils/adEligibility.js`). The first rule that matches decides:

  | Situation | Result |
  |---|---|
  | No cookie choice yet | No ads (`consent_pending`) |
  | Global Privacy Control | No ads (`gpc_opt_out`) |
  | CMP on, Google's tag failed to load | No ads (`cmp_failed`) |
  | CMP on, TCF applies | Google's message decides; WSF sets no non-personalised flag |
  | CMP on, TCF applicability unknown | No ads (`cmp_pending`) |
  | CMP on, TCF does not apply, US answer `pending`, `unavailable` or `opted_out` | No ads (`us_privacy_pending`, `us_privacy_unavailable`, `us_opt_out`) |
  | CMP on, TCF does not apply, no US law or not opted out, Marketing off | No ads (`marketing_declined`) |
  | CMP on, TCF does not apply, no US law or not opted out, Marketing on | Ads allowed |
  | CMP off | Simulated units only, with Marketing on; live units never render (`cmp_required`) |

- **Consent Mode** (`adSignals`): outside TCF regions, `granted` only with Marketing on, no GPC, and a US answer of `not_applicable` or `not_opted_out`. Otherwise `denied`. TCF regions are unchanged.
- **Later changes.** Every GPP event is re-read. An opt-out through Google's link while a story is open removes the units, sets `pauseAdRequests=1` and sends a `denied` Consent Mode update. No ad is requested again in that page view, even if the visitor reverses the opt-out. A new page load is needed.
- **Decision (reversible, owner's call):** an opt-out or refusal withholds advertising entirely, rather than relying on Google's RDP or non-personalised ads. This follows "prefer withholding" and introduces no restricted or limited ad mode. Restoring non-personalised ads for opted-out US visitors would be a deliberate, documented change to `adConsentGate`.

## 4. Consent experience (Task 3)

| Visitor wants to | How |
|---|---|
| Accept or reject | WSF banner (Accept all, Reject all, Manage choices); Google's European message where TCF applies |
| Manage or withdraw | Footer "Cookie settings" → Privacy choices. Withdrawal takes effect at once (units removed, requests paused). |
| Reopen Google's European message | Privacy choices → "Google advertising choices" (`showRevocationMessage`), shown where TCF applies |
| Exercise a US opt-out | Google's own "Do Not Sell or Share My Personal Information" link, which Google displays (the default is kept: `overrideDnsLink` is **not** used, so WSF cannot hide or break it). Also: Marketing off, or GPC. Privacy choices shows a "US state privacy choices" note where a US law applies, and "Your opt-out is in effect" after an opt-out. |

- **No conflict.** WSF never writes Google's signals, and Google's signals never rewrite WSF's stored choice. The stricter of the two always wins.
- **Prompts.** No WSF prompt is duplicated. The WSF banner and Google's European message can both appear in TCF regions; this is Phase 2 behaviour, because they cover different technologies.
- **Footer.** Unchanged ("Cookie settings").
- **Layouts.** Tested at 390 px (mobile, no horizontal scroll) and 1280 px.

## 5. Studio wording (Task 5)

`AdvertisingSettingsPanel.jsx` now describes what the code actually does:

- **Eligibility:** every condition, and the pages that never carry ads.
- **Prerequisites before real ads:** site approved in AdSense; policies updated; both Privacy & messaging messages published and the consent message switched on; unit IDs entered.
- **Master switch:** what On and Off do.
- **Emergency switch:** what it stops at once, and the open-tab caveat ("usually within about a minute, not guaranteed").
- **Test mode:** simulated units for Studio staff only; nothing sent to Google; readers see nothing.
- **Manual units:** requested once per page view; the listing placement is stored but not rendered yet.
- **Consent:** European consent, US state privacy, the "everywhere" rules, and the CMP being required for real ads.

No setting, default or validation changed.

## 6. Legal audit and policy sections (Task 6)

**Implementation (`backend/app/services/legal_audit.py`):**
- The Google Privacy & messaging entry now covers the US message, GPP and Google's link.
- New entry **"Google AdSense (display advertising)"**: Marketing, consent required, `configKey: "adsense"`, shown as configured only while live mode **and** the CMP are on. Its activation and withdrawal text is included.
- No legal page, CMS record or database row was written.

**Status today:** none of the processing below is active in production. Advertising, live mode and the CMP are off; only `/ads.txt` is published. The sections describe **planned** processing. Publish them before switching on the consent message or live mode, and adjust the effective date in Studio.

### 6.1 Privacy Policy: ready-to-paste section

> **Advertising (Google AdSense)**
>
> Women Shaping Futures plans to show advertising from Google AdSense on some public stories. Until advertising is switched on, no advertising technology runs on this site.
>
> When advertising is on, ads appear only on eligible public stories. They never appear on checkout, payment or purchase pages, account, sign-in or registration pages, Studio, legal or error pages, paid books, resources, courses or lessons, protected downloads, sponsored content, stories marked as having no advertising, or for active WSF Circle members.
>
> Google, as a third-party vendor, uses cookies and similar identifiers to serve ads. Google's use of advertising cookies enables it and its partners to serve ads to you based on your visits to this and other websites. Google processes this information under its own policies; see "How Google uses information from sites or apps that use our services" (https://policies.google.com/technologies/partner-sites). You can opt out of personalised advertising from Google at My Ad Center (https://myadcenter.google.com).
>
> **Your choices.** WSF requests advertising only when your choices allow it:
> - In the European Economic Area, the United Kingdom and Switzerland, Google's consent message asks for your choices for Google and its advertising partners. You can change them at any time from "Cookie settings" → "Google advertising choices".
> - Elsewhere, ads are requested only if you allow Marketing in "Cookie settings". You can withdraw at any time; ads stop on the page you are reading and are not requested again.
> - In US states with consumer privacy laws, Google shows a "Do Not Sell or Share My Personal Information" link. Once you opt out there of the sale or sharing of personal information or of targeted advertising, WSF requests no advertising for you.
> - If your browser sends Global Privacy Control, WSF treats it as an opt-out: Marketing stays off and no advertising is requested.
>
> Questions about these choices: hello@womenshapingfutures.org.

### 6.2 Cookie Policy: ready-to-paste rows and section

> **Advertising technologies (planned; not active until switched on)**
>
> | Technology | Provider | Purpose | When it runs | How to stop it |
> |---|---|---|---|---|
> | Google Privacy & messaging | Google | Shows Google's consent message (EEA, UK, Switzerland) and US state privacy link, and stores your answers (IAB TCF and Global Privacy Platform strings) so Google's advertising technology can read them | Only while switched on, on public pages; never on checkout, purchase, account or Studio pages | "Cookie settings" → "Google advertising choices"; Google's "Do Not Sell or Share" link |
> | Google AdSense | Google | Displays advertising on eligible stories; may use cookies or identifiers to show, measure and, with consent, personalise ads | Only on eligible stories, and only after your choices allow it | Withdraw Marketing in "Cookie settings"; Global Privacy Control; a US opt-out |
>
> The names and lifetimes of these cookies are set by Google, not by WSF. See https://policies.google.com/technologies/partner-sites.

### 6.3 Editorial Policy: ready-to-paste paragraph (where applicable)

> **Advertising and editorial independence.** Advertising on Women Shaping Futures is served automatically by Google AdSense in clearly labelled "Advertisement" spaces. Advertisers do not choose, review or influence our stories, and our editors do not choose individual ads. Sponsored content is labelled as sponsored and never carries AdSense advertising. Editors can mark any story as having no advertising.

The sections invent no retention periods, contacts, registrations or processing that WSF does not do. The cookie names and lifetimes are Google's, to be confirmed in a browser before going live.

## 7. Files changed

| File | Change |
|---|---|
| `frontend/src/utils/adConsent.js` | `usPrivacyFromGpp`, `US_PRIVACY_ALLOWS`, read-only GPP watcher, `usPrivacy` and `usStateApplies` getters; `adSignals` takes the US answer; header rewritten |
| `frontend/src/utils/adEligibility.js` | `adConsentGate` rewritten (rules in section 3) |
| `frontend/src/utils/adsense.js` | Live units need the CMP (`cmp_required`); `npaFor` comment |
| `frontend/src/components/ads/AdPlacement.jsx` | US answer in the gate and the re-render key; any non-positive consent halts requests |
| `frontend/src/components/consent/AdConsentManager.jsx` | Passes the US answer to Consent Mode |
| `frontend/src/components/consent/CookieConsent.jsx` | Marketing text; "US state privacy choices" section |
| `frontend/src/components/cms/AdvertisingSettingsPanel.jsx` | Wording only (section 5) |
| `backend/app/services/legal_audit.py` | Inventory (section 6); `configurable_status` reports AdSense |
| `backend/app/services/ad_consent_settings.py` | Docstring only |
| `frontend/src/utils/adConsent.test.js`, `adEligibility.test.js`, `adsense.test.js`, `backend/tests/test_legal_audit.py` | Tests (section 8) |
| `docs/ADSENSE_PHASE5_REPORT.md`, `WSF_PLATFORM_HARDENING_PROGRESS.md` | Documentation |

**Not changed:**
- The server eligibility rule, the API, CSP and security headers, `/ads.txt`, and the publisher ID handling.
- Payment, prices, checkout and guest checkout, commercial switches and entitlements.
- Content, books (Think Positive Always, Reflect on God's Word), courses and customers.
- No migration and no dependency change.

## 8. Tests

**Frontend (`node --test`): 528/528 passed, 0 failed, 0 skipped.** That is 514 at the baseline `8ddc248` (all passing), plus 14 new tests:

- **GPP parsing:** US National v1/v2/v3, Florida and state sections, `[-1]`, TCF-only, 15 malformed or failed shapes, a throwing getter, and the deprecated `uspv1` never relied on.
- **GPP watcher:** later changes, success = false, a missing API after the wait, a throwing API, read-only calls.
- **Consent Mode:** gdprApplies false is not permission.
- **Gate:** European accept or reject; US pending, unavailable, opted out and not opted out; GPC; Marketing; an exhaustive check that no combination produces WSF-requested non-personalised ads, or ads under GPC or a US opt-out.
- **Render:** `cmp_required`; new reasons honoured.
- **Source checks:** AdPlacement wiring.

Six existing assertions changed meaning on purpose (they asserted the old non-personalised-ads behaviour for GPC and Marketing refused).

**Lint:** oxlint exit 0, 65 warnings, none in a changed file. **Production build:** OK.

**Backend:** 31 files (advertising, ad eligibility, Phase 4, ad consent, legal audit, consent records, security headers, first paint, SPA shell, tracking, plus checkout, guest checkout, Circle checkout, USD-only pricing, currency defaults and Circle learning access): **827 passed, 0 failed, 0 skipped** (10 warnings, pre-existing). The full suite was not re-run: only frontend code and the legal inventory text changed (the last full run, at `dcad20e`, was 4,845 passed and 1 pre-existing date-dependent failure).

**Browser** (Playwright on the local fixture; fictional data and IDs; Google's CMP and `adsbygoogle.js` replaced by local stubs implementing the IAB TCF and GPP read APIs; no request left the machine): **55/55 passed.**

| Area | Checked |
|---|---|
| Studio | Wording, at desktop and 390 px |
| Consent message off | No unit, no loader, no Google request in live mode |
| European consent | Accept; WSF reject (Google decides); "Google advertising choices" reopens Google's message; GPC withholds |
| Outside TCF, no US law | Accept gives units with `npa=0` and Consent Mode granted; reject gives no loader at all |
| US, not opted out | Units, the "US state privacy choices" note, read-only GPP calls |
| US later opt-out | Units removed, requests paused, Consent Mode denied, nothing on the next story, still halted after reversal |
| US opted out | Nothing, "opt-out is in effect", refresh keeps it |
| Mobile 390 px | Dialog fits; one WSF banner |
| GPC | US + GPC withholds |
| Missing or failed signals | No GPP API, GPP error, GPP not ready and CMP blocked all give nothing |
| Withdrawal and refresh | Units removed and requests paused; nothing after refresh |
| SPA navigation | 16 protected, legal, premium, excluded, sponsored and 404 routes: no ad element, no request |
| Viewers | Active Circle member: no ads; expired member and non-Circle customer: eligible |
| Commerce | Premium book shows USD 15.00, no KES, no ad |
| Restore | Fixture settings restored to off |

**Not run:**
- The real Google tag. It is unreachable from this environment, and running it would contact Google.
- Real US geolocation. A real AdSense request.
- A full backend regression.

## 9. Remaining limitations and verification before activation

1. **Google's live behaviour is unverified here.** Google's pages could not be fetched; the real tag was never run. Before turning the CMP on in production, on a staging copy or in a private window with the CMP on (advertising still off):
   - Confirm `__gpp` exists, and `__gpp('ping', console.log)` shows `signalStatus: 'ready'`, `supportedAPIs` and `applicableSections`. Check from a US state (VPN), from the EEA, and from elsewhere.
   - Confirm Google's "Do Not Sell or Share" link appears for US visitors, and that `usnat` shows `SaleOptOut: 1` after opting out.
2. **If Google does not expose `__gpp` to non-US visitors,** every visitor outside the EEA, UK and Switzerland gets `us_privacy_unavailable`, so no ads. This is the conservative failure mode by design, but it would block revenue. Confirm it in step 1. Any relaxation must be a documented owner decision.
3. A US opt-out reversed during the same page view needs a new page load before ads return.
4. WSF cannot open Google's US dialog itself. That needs `overrideDnsLink` and a WSF-placed link; it was deliberately not done, so Google's own link is never hidden.
5. **Still open from Phase 4 and required before live activation:** reliable emergency shutdown for tabs that are already open.
6. Re-read the Google help pages in section 1, and get the policy text (section 6) reviewed before publishing.

## 10. Rollback

- Frontend and documentation only, plus a legal-inventory text change. No migration, no data, no setting.
- Rolling back means redeploying the previous frontend build and backend code (`dcad20e`).
- With advertising and the CMP off (today's production state), Phase 5 changes nothing a visitor sees except the Studio wording. Rolling back is therefore observable only in Studio and in the legal audit inventory.
