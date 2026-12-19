// AdSense Phase 2: Google Privacy & messaging (Google's certified consent
// platform) and the Consent Mode v2 advertising signals.
//
// INACTIVE unless Studio switches it on (public settings `adConsent`, present
// only with a saved publisher ID; backend app/services/ad_consent_settings.py).
//
//   Off (default)        nothing: no script, no dataLayer, no cookie, no frame.
//   On                   Google's Privacy & messaging tag loads from its fixed
//                        URL on public pages (never checkout, purchase-access
//                        or token pages; Studio and account pages use other
//                        layouts). Google decides by region which message to
//                        show: its IAB TCF message for the EEA, the UK and
//                        Switzerland, as configured in AdSense.
//
// Advertising signals (ad_storage, ad_user_data, ad_personalization) start
// "denied" and change only like this (adSignals below):
//   - Where TCF applies (gdprApplies true), Google's message decides; WSF
//     sends nothing, except "denied" while the browser sends Global Privacy
//     Control.
//   - Where it does not (gdprApplies false), WSF's own Marketing choice
//     decides (already false under Global Privacy Control).
//   - While it is unknown (tag still loading, or blocked), they stay denied.
// No ad is requested here: ad units arrive in a later phase, and only while
// advertising is switched on in Studio.

export const GOOGLE_CMP_BASE = 'https://fundingchoicesmessages.google.com/i/'
export const CMP_PUBLISHER_PATTERN = /^pub-[0-9]{16}$/

const DENIED_DEFAULTS = {
  ad_storage: 'denied',
  analytics_storage: 'denied',
  ad_user_data: 'denied',
  ad_personalization: 'denied',
}

/** The Consent Mode update WSF should send, or null to send nothing. */
export function adSignals({ marketing, gpc, gdprApplies }) {
  if (gdprApplies === true) return gpc ? { ad_user_data: 'denied', ad_personalization: 'denied' } : null
  if (gdprApplies !== false) return null
  const value = marketing && !gpc ? 'granted' : 'denied'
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
        if (!success || !data || typeof data.gdprApplies !== 'boolean') return
        if (data.gdprApplies === gdprApplies) return
        gdprApplies = data.gdprApplies
        notify()
      })
    } catch {
      /* a broken third-party API leaves the signals denied */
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
