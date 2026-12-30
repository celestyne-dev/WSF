// AdSense Phase 2 + Phase 5: Google Privacy & messaging (Google's certified
// consent platform), the US state privacy signals it publishes, and the
// Consent Mode v2 advertising signals.
//
// INACTIVE unless Studio switches it on (public settings `adConsent`, present
// only with a saved publisher ID; backend app/services/ad_consent_settings.py).
//
//   Off (default)        nothing: no script, no dataLayer, no cookie, no frame.
//   On                   Google's Privacy & messaging tag loads from its fixed
//                        URL on public pages (never checkout, purchase-access
//                        or token pages; Studio and account pages use other
//                        layouts). The ONE tag serves every message published
//                        in AdSense: the European regulations (IAB TCF)
//                        message in the EEA, the UK and Switzerland, and the
//                        US state regulations message, with Google's own
//                        "Do Not Sell or Share My Personal Information" link,
//                        in the US states selected in AdSense.
//
// WSF only READS Google's signals; it never writes, encodes or edits a TCF or
// GPP string:
//   - IAB TCF API (__tcfapi): whether TCF applies (gdprApplies).
//   - IAB Global Privacy Platform API (__gpp, CMP API 1.1): the US state
//     section in force and its opt-outs (usPrivacyFromGpp below). Read with
//     addEventListener, so a later opt-out (Google's link) is picked up at
//     once. Pending, missing, malformed or failed data is never "allowed".
//     The deprecated US Privacy string (uspv1, __uspapi) is not used.
//   - Google's Privacy & messaging JavaScript API: the initial US state
//     answer (googlefc.usstatesoptout.getInitialUsStatesOptOutStatus(),
//     read from the documented INITIAL_US_STATES_OPT_OUT_DATA_READY callback
//     and compared only with Google's own runtime enum). combineUsPrivacy
//     below: it can only make the answer STRICTER, except in one case:
//     Google's own "does not apply" stands in for a GPP API that never
//     appeared (visitors outside the US, where the API may not be offered).
//
// Advertising signals (ad_storage, ad_user_data, ad_personalization) start
// "denied" and change only like this (adSignals below):
//   - Where TCF applies (gdprApplies true), Google's message decides; WSF
//     sends nothing, except "denied" while the browser sends Global Privacy
//     Control.
//   - Where it does not (gdprApplies false), "granted" only with WSF's own
//     Marketing choice, no Global Privacy Control AND a known US state
//     answer of "not opted out" (or no US state law in force); otherwise
//     "denied". gdprApplies false is NOT permission by itself.
//   - While TCF applicability is unknown (tag loading or blocked), they stay
//     denied.
// No ad is requested here: ad units live in utils/adsense.js and render only
// through utils/adEligibility.js adConsentGate, which uses the same signals.

import { isSensitivePath } from './sensitivePaths.js'

export const GOOGLE_CMP_BASE = 'https://fundingchoicesmessages.google.com/i/'

// Phase 5.1: the Content Security Policy of a visit is the one sent with its
// FIRST document (single-page navigation keeps it), and the server adds
// Google's consent-message origins only on documents where the tag may load
// (backend security_headers.consent_message_document, kept in step by a
// test). So the tag loads only when both the first document and the current
// page allow it: never in Studio, never on pages whose URL may carry a
// secret or private order state, and never after arriving through one.
const NO_CONSENT_MESSAGE_SECTIONS = ['/admin', '/api']
export function consentMessageDocument(pathname) {
  const path = pathname || '/'
  if (NO_CONSENT_MESSAGE_SECTIONS.some((section) => path === section || path.startsWith(`${section}/`))) return false
  return !isSensitivePath(path)
}
export const INITIAL_DOCUMENT_PATH = typeof window !== 'undefined' ? window.location?.pathname || '/' : '/'
export const CMP_PUBLISHER_PATTERN = /^pub-[0-9]{16}$/

const DENIED_DEFAULTS = {
  ad_storage: 'denied',
  analytics_storage: 'denied',
  ad_user_data: 'denied',
  ad_personalization: 'denied',
}

// US state privacy, from Google's GPP data (usPrivacyFromGpp):
//   pending         Google's tag has not answered yet, or is processing a
//                   change (signalStatus "not ready")
//   unavailable     no GPP API, an error, or data WSF cannot read safely
//   not_applicable  no US state section is in force for this visitor
//   not_opted_out   a US state section is in force; no opt-out
//   opted_out       sale, sharing or targeted-advertising opt-out (or GPC)
export const US_PRIVACY_ALLOWS = Object.freeze(['not_applicable', 'not_opted_out'])

// Opt-out fields of the IAB US sections, all coded 0 = not applicable,
// 1 = opted out, 2 = did not opt out. US National v1/v2 and the state
// sections use the first three (Google's message sets exactly these); US
// National v3 (MSPA, November 2026) uses MspaOptOut.
const OPT_OUT_FIELDS = ['SaleOptOut', 'SharingOptOut', 'TargetedAdvertisingOptOut', 'MspaOptOut']

/** The US state privacy answer from a GPP PingReturn (IAB GPP CMP API 1.1).
 * Pure; never throws. Anything WSF cannot read safely is "unavailable". */
export function usPrivacyFromGpp(ping) {
  try {
    if (!ping || typeof ping !== 'object' || ping.cmpStatus === 'error') return 'unavailable'
    if (ping.signalStatus !== 'ready') return ping.signalStatus === 'not ready' ? 'pending' : 'unavailable'
    const applicable = ping.applicableSections
    if (!Array.isArray(applicable) || applicable.length === 0) return 'unavailable'
    if (applicable.length === 1 && applicable[0] === -1) return 'not_applicable'
    // Section IDs -> API prefixes, from the CMP's own supportedAPIs ("7:usnat").
    const prefixes = new Map()
    for (const entry of Array.isArray(ping.supportedAPIs) ? ping.supportedAPIs : []) {
      const m = /^(\d+):([a-z0-9]+)$/i.exec(String(entry))
      if (m) prefixes.set(Number(m[1]), m[2].toLowerCase())
    }
    const usSections = []
    for (const id of applicable) {
      const prefix = prefixes.get(id)
      if (!Number.isInteger(id) || id <= 0 || !prefix) return 'unavailable'
      if (prefix === 'uspv1') continue // deprecated; never relied on
      if (prefix.startsWith('us')) usSections.push(prefix)
    }
    if (usSections.length === 0) return 'not_applicable'
    let readable = false
    for (const prefix of usSections) {
      const raw = ping.parsedSections?.[prefix]
      const parts = (Array.isArray(raw) ? raw : [raw]).filter((x) => x && typeof x === 'object')
      if (!parts.length) return 'unavailable'
      for (const part of parts) {
        if (part.Gpc === true) return 'opted_out'
        for (const field of OPT_OUT_FIELDS) {
          if (!(field in part)) continue
          if (part[field] === 1) return 'opted_out'
          if (![0, 2].includes(part[field])) return 'unavailable'
          readable = true
        }
      }
    }
    return readable ? 'not_opted_out' : 'unavailable'
  } catch {
    return 'unavailable'
  }
}

// Google's initial US state answer (googlefc.usstatesoptout). Mapped from
// Google's runtime enum object by key name only, never by a guessed number;
// a missing API, enum, key or unexpected value is "unknown".
//   does_not_apply  no US state regulation applies to this visitor
//   not_opted_out   a US state regulation applies; no opt-out at page load
//   opted_out       opted out (at page load)
//   unknown         anything else, including Google's own UNKNOWN
export function fcUsStatus(googlefc) {
  try {
    const api = googlefc?.usstatesoptout
    const values = api?.InitialUsStatesOptOutStatusEnum
    if (!api || typeof api.getInitialUsStatesOptOutStatus !== 'function' || !values || typeof values !== 'object') return 'unknown'
    const status = api.getInitialUsStatesOptOutStatus()
    if (status === undefined || status === null) return 'unknown'
    const names = { OPTED_OUT: 'opted_out', NOT_OPTED_OUT: 'not_opted_out', DOES_NOT_APPLY: 'does_not_apply' }
    const matches = Object.keys(names).filter((key) => key in values && values[key] !== undefined && values[key] === status)
    if (matches.length !== 1) return 'unknown'
    if ('UNKNOWN' in values && values.UNKNOWN === status) return 'unknown'
    return names[matches[0]]
  } catch {
    return 'unknown'
  }
}

/**
 * The US state privacy answer WSF acts on, from the GPP answer
 * (usPrivacyFromGpp, or "unavailable") and Google's initial answer
 * (fcUsStatus). Pure.
 *   - Any opt-out from either side wins: opted_out.
 *   - The two disagreeing on whether a US regulation applies: unavailable.
 *   - GPP decides in every other case, except: when the GPP API never
 *     appeared at all (gppAbsent; not an error or unreadable data), Google's
 *     own "does not apply" counts as not_applicable. Google's "not opted
 *     out" never replaces GPP: without GPP a later opt-out through Google's
 *     link could not be followed.
 */
export function combineUsPrivacy(gpp, fc, { gppAbsent = false } = {}) {
  if (gpp === 'opted_out' || fc === 'opted_out') return 'opted_out'
  if (gpp === 'not_applicable' && fc === 'not_opted_out') return 'unavailable'
  if (gpp === 'not_opted_out' && fc === 'does_not_apply') return 'unavailable'
  if (gpp === 'unavailable' && gppAbsent && fc === 'does_not_apply') return 'not_applicable'
  return ['pending', 'not_applicable', 'not_opted_out'].includes(gpp) ? gpp : 'unavailable'
}

/** The Consent Mode update WSF should send, or null to send nothing. */
export function adSignals({ marketing, gpc, gdprApplies, usPrivacy }) {
  if (gdprApplies === true) return gpc ? { ad_user_data: 'denied', ad_personalization: 'denied' } : null
  if (gdprApplies !== false) return null
  const value = marketing && !gpc && US_PRIVACY_ALLOWS.includes(usPrivacy) ? 'granted' : 'denied'
  return { ad_storage: value, ad_user_data: value, ad_personalization: value }
}

/** The gtag queue with all-denied Consent Mode defaults. Reuses the one GA4
 * created (utils/trackers/ga4.js), which has the same defaults. */
export function ensureGtag(win) {
  if (!win.dataLayer) win.dataLayer = []
  if (!win.gtag) {
    win.gtag = function gtag() {
      // gtag.js requires the arguments object itself, not an array.
      // eslint-disable-next-line prefer-rest-params
      win.dataLayer.push(arguments)
    }
    win.gtag('consent', 'default', { ...DENIED_DEFAULTS })
  }
  return win.gtag
}

export function createGoogleCmp({ win = window, doc = document, wait = (fn, ms) => setTimeout(fn, ms) } = {}) {
  let publisherId = null
  let loaded = false
  let loadedId = null
  let failed = false // the tag could not load (blocked, offline)
  let gdprApplies // undefined = not known yet
  let messageVisible = false // Google's European dialog on screen (TCF cmpuishown)
  let usPrivacy = 'pending'
  let gppPrivacy = 'pending' // usPrivacyFromGpp, or unavailable
  let gppAbsent = false // no __gpp API at all after ~10 s
  let fcPrivacy = 'unknown' // fcUsStatus, once Google says it is ready
  let lastSignals = null
  const listeners = new Set()

  function notify() {
    listeners.forEach((fn) => {
      try {
        fn()
      } catch {
        /* one listener must not break the others */
      }
    })
  }

  // Google's tag looks for this frame to know its code is on the page (the
  // inline snippet AdSense shows does the same; inline scripts are not
  // allowed by WSF's CSP, so it lives here).
  function signalPresent(tries = 0) {
    if (win.frames?.googlefcPresent) return
    if (!doc.body) {
      if (tries < 50) wait(() => signalPresent(tries + 1), 50)
      return
    }
    const frame = doc.createElement('iframe')
    frame.name = 'googlefcPresent'
    frame.title = ''
    frame.setAttribute('aria-hidden', 'true')
    frame.tabIndex = -1
    frame.style.cssText = 'display:none;width:0;height:0;border:0'
    doc.body.appendChild(frame)
  }

  // The IAB TCF API (__tcfapi) appears once Google's tag runs; it says
  // whether TCF applies to this visitor and reports later changes.
  function watchTcf(tries = 0) {
    if (typeof win.__tcfapi !== 'function') {
      if (tries < 40) wait(() => watchTcf(tries + 1), 250)
      return
    }
    try {
      win.__tcfapi('addEventListener', 2, (data, success) => {
        if (!success || !data) return
        // Phase 5.1: IAB TCF eventStatus "cmpuishown" = Google's European
        // dialog is on screen; "useractioncomplete" or "tcloaded" = it is not.
        // Used only to keep WSF's own banner out of its way (messageVisible).
        const ui = data.eventStatus === 'cmpuishown' ? true : ['useractioncomplete', 'tcloaded'].includes(data.eventStatus) ? false : messageVisible
        let changed = ui !== messageVisible
        messageVisible = ui
        if (typeof data.gdprApplies === 'boolean' && data.gdprApplies !== gdprApplies) {
          gdprApplies = data.gdprApplies
          changed = true
        }
        if (changed) notify()
      })
    } catch {
      /* a broken third-party API leaves the signals denied */
    }
  }

  // The IAB GPP API (__gpp) carries the US state section Google's message
  // writes. Every event repeats the full PingReturn, so the answer always
  // reflects Google's latest state; no API after ~10 s = unavailable.
  function recompute() {
    const next = combineUsPrivacy(gppPrivacy, fcPrivacy, { gppAbsent })
    if (next === usPrivacy) return
    usPrivacy = next
    notify()
  }
  function setGpp(next, absent = false) {
    gppPrivacy = next
    gppAbsent = absent
    recompute()
  }
  function watchGpp(tries = 0) {
    if (typeof win.__gpp !== 'function') {
      if (tries < 40) wait(() => watchGpp(tries + 1), 250)
      else setGpp('unavailable', true)
      return
    }
    try {
      win.__gpp('addEventListener', (evt, success) => {
        if (!success) return setGpp('unavailable')
        setGpp(usPrivacyFromGpp(evt?.pingData))
      })
    } catch {
      setGpp('unavailable') // a broken third-party API never means "allowed"
    }
  }
  // Google's documented callback for its initial US state answer. If it
  // never fires (key renamed, message not served), fcPrivacy stays unknown
  // and GPP alone decides.
  function watchFc() {
    try {
      win.googlefc.callbackQueue.push({
        INITIAL_US_STATES_OPT_OUT_DATA_READY: () => {
          fcPrivacy = fcUsStatus(win.googlefc)
          recompute()
        },
      })
    } catch {
      /* unknown: GPP alone decides */
    }
  }

  return {
    get active() {
      return Boolean(publisherId) && loaded
    },
    get scriptLoaded() {
      return loaded
    },
    get gdprApplies() {
      return gdprApplies
    },
    /** Google's European consent dialog is on screen (IAB TCF eventStatus
     * "cmpuishown"). WSF's banner waits meanwhile, so the two never stack. */
    get messageVisible() {
      return messageVisible
    },
    /** US state privacy answer (see US_PRIVACY_ALLOWS); "pending" until read. */
    get usPrivacy() {
      return usPrivacy
    },
    /** True when a US state privacy law is in force for this visitor. */
    get usStateApplies() {
      return usPrivacy === 'opted_out' || usPrivacy === 'not_opted_out'
    },
    /** True when Google's tag failed to load: consent stays unknown, so
     * no advertising (Phase 3, utils/adEligibility.js adConsentGate). */
    get failed() {
      return failed
    },
    /** Publisher ID ("pub-" + 16 digits) from public settings; anything
     * else = inactive. A loaded tag cannot be unloaded: switching it off in
     * Studio stops WSF's signals now and the tag on the next page load. */
    configure(next) {
      const valid = typeof next === 'string' && CMP_PUBLISHER_PATTERN.test(next) ? next : null
      // Once Google's tag is on the page, only its own publisher ID counts.
      const effective = loadedId && valid !== loadedId ? null : valid
      if (effective !== publisherId) {
        publisherId = effective
        notify()
      }
    },
    load() {
      if (loaded || !publisherId) return
      loaded = true
      loadedId = publisherId
      ensureGtag(win)
      win.googlefc = win.googlefc || {}
      win.googlefc.callbackQueue = win.googlefc.callbackQueue || []
      const script = doc.createElement('script')
      script.async = true
      script.src = `${GOOGLE_CMP_BASE}${encodeURIComponent(publisherId)}?ers=1`
      script.dataset.wsfTracker = 'google-cmp'
      script.onerror = () => {
        failed = true
        notify()
      }
      doc.head.appendChild(script)
      signalPresent()
      watchTcf()
      watchGpp()
      watchFc()
    },
    /** Sends a Consent Mode update when it differs from the last one. */
    applySignals(signals) {
      if (!this.active || !signals) return false
      const key = JSON.stringify(signals)
      if (key === lastSignals) return false
      lastSignals = key
      ensureGtag(win)('consent', 'update', { ...signals })
      return true
    },
    /** Reopens Google's message so the visitor can change their answer. */
    showChoices() {
      if (!this.active) return
      win.googlefc.callbackQueue.push(() => win.googlefc.showRevocationMessage?.())
    },
    onChange(listener) {
      listeners.add(listener)
      return () => listeners.delete(listener)
    },
  }
}

// One per page load (a loaded tag cannot be unloaded).
export const googleCmp = typeof window !== 'undefined' && typeof document !== 'undefined' ? createGoogleCmp() : null
