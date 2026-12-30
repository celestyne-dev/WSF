# AdSense production verification guide (Phase 5)

Use this guide after the Phase 5 code is deployed and **before** real advertising is switched on. It checks consent, opt-outs, the emergency switch and the excluded pages without generating ad impressions.

## Ground rules

- **Never generate impressions or clicks.** Keep **Advertising off** (master switch) during steps 1–8. Units never render while it is off, and the eligibility answer is `advertising_off`. Do not click any ad, ever.
- **Google's message is public once switched on.** Turning on the consent message (Studio → Advertising → Consent → Google's consent message) loads Google's tag for **every** visitor on public pages, even with advertising off. Do it in a quiet hour, or limit the window. Turn it back off afterwards if activation is not planned for that day.
- **Use isolated sessions.** For every scenario, use a fresh private (incognito) window or a separate browser profile, closed afterwards. Never use the Studio admin's normal profile: Google stores its choices in cookies on the visitor's browser, and those would leak into later scenarios.
- **Location checks need a real location.** WSF never guesses jurisdiction from browser language or time zone, and neither should these tests. The preview parameters below force Google's message regardless of location. To see what a real visitor in a region sees, use a reputable VPN exit in that region, in a fresh private window.
- **Record each result** (pass/fail, date, browser, VPN region) in the deployment log.

## Google's preview parameters (documented by Google)

Google documents these URL parameters for testing Privacy & messaging. They are for testing only and affect only the browser that opens the URL. Source: Privacy & Messaging JavaScript API, `developers.google.com/funding-choices/fc-api-docs`, and Ad Manager / AdSense Help on previewing messages. These pages could not be opened from the development environment; re-read them before testing.

| Parameter | Effect |
|---|---|
| `?fc=alwaysshow` | Shows the published message whatever the visitor's location, even if the visitor already answered. The message must be **published** for the site. |
| `?fc=alwaysshow&fctype=gdpr` | Forces the European regulations (TCF) message. |
| `?fc=alwaysshow&fctype=ccpa` | Forces the US state regulations message (Google kept the older parameter name). |
| `?fc=alwaysshow&fctype=usnat` | US message as for any regulated US state except Florida. Google writes the decision as if the visitor were in such a state. |
| `?fc=alwaysshow&fctype=usfl` | US message as for Florida. |
| `?fc=alwaysshow&fctype=gdpr_limited` | Shown in AdSense's own preview guidance for the limited-ads variant (not used by WSF). |

**Using them safely:**
1. Advertising off, consent message on (see above).
2. Fresh private window, on a public story, for example `https://womenshapingfutures.org/<story-slug>?fc=alwaysshow&fctype=usnat`.
3. A forced message writes a **real** choice into that browser's cookies. Close the window afterwards. Never use these URLs in a profile that later tests another region.
4. A preview forces the **message**. It does not necessarily change TCF's `gdprApplies` or GPP's `applicableSections` for WSF's checks. Use a VPN when the test is about what WSF does with the region's signals (rows marked "VPN" below).
5. One community report says `fc=alwaysshow` sometimes answers HTTP 204 (no message). If that happens, check the message is published for this site and retry later; do not change the AdSense account.

**Previews need a full page load.** Google's tag reads `fc` and `fctype` once, when it loads. Open the preview URL directly (address bar or reload), never by clicking through the site. The European dialog covers the page and WSF's banner waits behind it, reappearing after you answer (Phase 5.1). The US message is a **link** ("Do Not Sell or Share My Personal Information"), not a dialog. If no Google interface appears at all, run the diagnostics in `docs/ADSENSE_PHASE51_CMP_AUDIT.md` section 8, first in Chrome or Firefox, then in Edge.

## Console checks (read only)

Run these in the browser developer console of the private window. They only **read** Google's state.

```js
__tcfapi('ping', 2, (p) => console.log('TCF', p))
```

```js
__gpp('ping', (p) => console.log('GPP', p))
```

```js
googlefc.callbackQueue.push({ INITIAL_US_STATES_OPT_OUT_DATA_READY: () => console.log('US initial', googlefc.usstatesoptout.getInitialUsStatesOptOutStatus(), googlefc.usstatesoptout.InitialUsStatesOptOutStatusEnum) })
```

```js
fetch('/api/v1/ads/status', { credentials: 'omit', cache: 'no-store' }).then((r) => r.json()).then(console.log)
```

Never call `__tcfapi` or `__gpp` with any other command, and never set Google's cookies by hand.

## 1. Google European consent message (EEA, UK, Switzerland)

1. VPN in an EEA country (repeat for the UK and Switzerland if possible). Fresh private window, public story.
2. **Expect:** Google's message with Consent, Do not consent and Manage options, plus WSF's own cookie banner.
3. Console: TCF `gdprApplies: true`.
4. **Accept** in Google's message, then reopen it: Cookie settings → "Google advertising choices" should open Google's message again.
5. **Do not consent:** new private window, choose Do not consent. Google's message closes and the TCF string records the refusal.
6. Preview without a VPN: `?fc=alwaysshow&fctype=gdpr` shows the message layout. It does not set `gdprApplies` for WSF.

## 2. Google US privacy message (US states)

1. VPN in a regulated US state, for example California. Fresh private window, public story.
2. **Expect:** Google's "Do Not Sell or Share My Personal Information" link (Google places it; WSF does not hide or override it).
3. Console: GPP `signalStatus: 'ready'`, `applicableSections` contains a US section (for example 7 or 8), `parsedSections.usnat` (or the state prefix) shows `SaleOptOut`, `SharingOptOut`, `TargetedAdvertisingOptOut` = 2.
4. Console: the "US initial" line shows the `NOT_OPTED_OUT` value of Google's enum.
5. Cookie settings shows the "US state privacy choices" box.
6. Preview without a VPN: `?fc=alwaysshow&fctype=usnat` and `&fctype=usfl` show the link and dialog.

## 3. Visitors outside Europe and the US — required before activation

This is the one behaviour that could not be verified in development.

1. VPN in a country outside the EEA, UK, Switzerland and the US (for example Kenya, Canada, Australia). Fresh private window, public story.
2. Record exactly:
   - TCF ping: is `__tcfapi` defined? Is `gdprApplies` `false`?
   - GPP ping: is `__gpp` defined? Is `applicableSections` `[-1]`?
   - US initial status: does the callback fire, and is the value the `DOES_NOT_APPLY` value of Google's enum?
3. **How WSF behaves with each result:**

| TCF `gdprApplies` | GPP | Google's US initial status | WSF result |
|---|---|---|---|
| `false` | defined, `[-1]` | any but OPTED_OUT | **Eligible** (with Marketing accepted) |
| `false` | not defined after ~10 s | `DOES_NOT_APPLY` | **Eligible** (with Marketing accepted), after a ~10 s wait |
| `false` | not defined | callback never fires, or `UNKNOWN` | **No ads** (`us_privacy_unavailable`) |
| not answered | any | any | **No ads** (`cmp_pending`) |

4. If the result is one of the "No ads" rows, advertising outside Europe and the US will not run. That is the intended conservative behaviour. Report the exact console output: any relaxation must be a deliberate code change based on what Google actually provides, not a guess.
5. With advertising off you cannot see units. To check WSF's own decision, sign in to Studio in **another** private window and use test mode (step 9).

## 4. Accepting and rejecting consent (WSF banner)

1. Region outside the EEA, UK and Switzerland. Fresh private window.
2. **Accept all:** Cookie settings shows Marketing on.
3. **Reject all** (new window): Marketing off. Once advertising is live, a visitor who rejects gets **no ad request at all**. WSF never asks Google for non-personalised ads.

## 5. Withdrawing consent

1. After Accept all, open Cookie settings and choose Reject all (or turn Marketing off).
2. **Expect:** the choice is saved. With live ads, units disappear at once and no further ad request is made in that page view. Reload: still none.
3. EEA: "Google advertising choices" reopens Google's message to withdraw there.

## 6. US opt-out

1. US VPN, fresh private window. Click Google's "Do Not Sell or Share My Personal Information" link and confirm the opt-out.
2. Console: GPP shows the opt-out fields = 1. The US initial status after a reload shows `OPTED_OUT`.
3. Cookie settings shows "Your opt-out is in effect: WSF requests no advertising for you."
4. With live ads, units disappear at once, and stay off on reload.

## 7. Global Privacy Control

1. Use a browser with GPC on (for example Firefox with `privacy.globalprivacycontrol.enabled`, Brave, or the DuckDuckGo browser).
2. Console: `navigator.globalPrivacyControl === true`.
3. **Expect:** Marketing is locked off, and no ad is ever requested, in every region.

## 8. Emergency shutdown (advertising can stay off; use test mode)

Test mode shows **simulated** units to Studio staff only, and nothing contacts Google.

1. Studio: Advertising **on**, **Test mode on**, emergency off, consent message as configured. Readers see nothing; only Studio staff see simulated units.
2. Window A (Studio staff, private window, signed in, Marketing accepted in the cookie banner): open a public story and confirm the simulated units.
3. Window B (Studio): turn the **Emergency switch on** and save.
4. **Expect in window A, with the tab visible:** units disappear within about one minute (at the next status check), with no reload.
5. Background tab: in window A, open another tab for two minutes, switch the emergency on (or off and on again), then return. **Expect:** units disappear within a second or two of returning.
6. Failed check: with DevTools → Network → Offline (or blocking `/api/v1/ads/status`), units disappear at the next check.
7. SPA navigation: with the emergency on, click to another story: no units.
8. Console: `/api/v1/ads/status` answers `{"active": false}` with `Cache-Control: no-store`.
9. Turn the emergency switch off, and Advertising off, test mode on again.

**Expected latency, and what it cannot do:**
- Visible tab with an ad on screen: at most about 60 s plus one request (a busy device can run timers late).
- Background tab: when the reader returns, within one request.
- Pages opened after the switch: no ads at all.
- A failed or unreadable status answer removes the ads (fails closed).
- Ads already served, impressions already counted and requests already sent to Google **cannot be reversed**. Google's script stays loaded until the next full page load, but WSF tells it to pause (`pauseAdRequests = 1`) and requests nothing more.
- Each open tab with an ad on screen makes one small request a minute. Hidden tabs, Circle members, excluded pages and visitors without consent make none.

## 9. WSF Circle members

Readers never see simulated units in a production build, so check the server's decision instead.

1. Test mode on, advertising on (simulated units only). Sign in as a real active member (not a staff account) in a private window, then open a public story.
2. In the Network tab, open the `/api/v1/ads/eligibility?kind=article&slug=…` response. **Expect:** `eligible: false` with a member reason.
3. **Expect:** `/api/v1/ads/status` is never requested for this member.

## 10. Paid resources and courses

Open a paid book (for example Think Positive Always, Reflect on God's Word), a resource, a course and a lesson. **Expect:** no ad element (`[data-wsf-ad-slot]` absent), and prices unchanged in USD.

## 11. Checkout and account pages

Open `/checkout/...`, `/purchases`, `/account`, `/login`, `/register` and the password pages. **Expect:**
- no ad element;
- Google's consent tag is not loaded (no `fundingchoicesmessages` request in the Network tab);
- `adsbygoogle.js` is never loaded;
- checkout works as before.

Do **not** complete a real payment for this test.

## After verification

Restore the agreed state: advertising off, emergency off, test mode on, unit IDs empty, consent message as agreed. Activation of real advertising is a separate, owner-approved step.
