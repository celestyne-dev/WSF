// AdSense Phase 4: the ad unit runtime in the browser.
//
// Builds on Phase 3 (utils/adEligibility.js): the SERVER decides whether this
// viewer may see advertising on this page (site switches, emergency switch,
// page, sponsored / editor exclusion, substance, Circle membership,
// purchases), the browser adds consent. This module decides only HOW an
// eligible placement renders:
//
//   test mode (Studio default)  a SIMULATED unit: drawn locally, labelled as
//                               a simulation; no Google script, no Google
//                               request of any kind. Shown only to Studio
//                               staff (to check placements on the real site)
//                               or in a build made with
//                               VITE_AD_SIMULATION=all (local development and
//                               automated browser tests; never production).
//   live mode (test mode off)   Google's official AdSense ad code: the async
//                               adsbygoogle.js loader (once per page load)
//                               and one <ins class="adsbygoogle"> per unit,
//                               filled by one adsbygoogle.push({}).
//
// Google documents a test parameter (adtest) for its search ads only, not
// for these display units, so nothing here relies on one: test mode never
// contacts Google at all.
//
// Invalid-traffic rules: a unit is requested once when it mounts and never
// refreshed, re-requested or retried (no timers, no reload on failure, no
// re-push on resize or scroll); a failed script load stays failed for the
// rest of the page view. Nothing here clicks, scrolls to or interacts with
// an ad.

import { readCspNonce } from './cspNonce.js'

export const ADSENSE_SCRIPT = 'https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js'
export const PUBLISHER_PATTERN = /^ca-pub-[0-9]{16}$/
export const UNIT_PATTERN = /^[0-9]{8,12}$/

// Phase 4 placements. "listing" (topic and series listings) is kept as a
// Studio setting for a later phase and never renders.
export const ACTIVE_SLOTS = Object.freeze(['inArticle1', 'inArticle2', 'sidebar'])

// Server reasons meaning advertising is off for the whole site: stop all
// further ad requests for this page view.
export const SITE_OFF_REASONS = Object.freeze(['advertising_off', 'emergency_off', 'no_publisher'])

/** Consent gate personalisation -> the AdSense non-personalised flag:
 * true = requestNonPersonalizedAds=1, false = 0, null = leave it to Google's
 * consent message (TCF region). Since Phase 5 the gate only allows true or
 * 'google' (a refusal or opt-out withholds advertising instead), so WSF
 * itself never asks for non-personalised ads; `true` stays as a safe
 * fallback for anything unexpected. */
export function npaFor(personalised) {
  if (personalised === 'google') return null
  return personalised !== true
}

/**
 * How one placement renders. Pure.
 *   config      mapAdvertisingConfig(public settings)
 *   decision    the server answer (useAdEligibility)
 *   gate        adConsentGate(...)
 *   slot        placement key
 *   preview     may this viewer see simulated units (staff / test build)
 *   runtime     loader snapshot {status, halted, npa}
 *   siteStatus  Phase 5 follow-up, the open-page switch check
 *               (utils/adStatus.js statusAllows): 'on' to render; 'off'
 *               (advertising off, emergency switch, failed check) or
 *               anything else ('pending': no fresh answer yet) withholds.
 * Returns {render:false, reason} or {render:true, mode, unitId, npa}.
 */
export function resolveAdRender({ config, decision, gate, slot, preview, runtime, siteStatus }) {
  if (!config?.active) return { render: false, reason: 'advertising_off' }
  if (!ACTIVE_SLOTS.includes(slot)) return { render: false, reason: 'placement_inactive' }
  if (!decision?.eligible) return { render: false, reason: decision?.reason || 'unknown' }
  if (!gate?.allowed) return { render: false, reason: gate?.reason || 'consent_pending' }
  if (siteStatus !== 'on') return { render: false, reason: siteStatus === 'off' ? 'status_off' : 'status_pending' }
  // Either side saying "test mode" means simulate: the public flag from page
  // load, or the fresher eligibility answer.
  if (config.testMode || decision.testMode !== false) {
    return preview ? { render: true, mode: 'simulated', unitId: null, npa: npaFor(gate.personalised) } : { render: false, reason: 'test_mode' }
  }
  // Phase 5: real Google ad requests only with Google's certified consent
  // message running (simulated units above never contact Google).
  if (gate.cmpOff) return { render: false, reason: 'cmp_required' }
  const unitId = config.slots?.[slot]
  if (!config.publisherId || !unitId) return { render: false, reason: 'no_unit_id' }
  if (runtime?.halted) return { render: false, reason: 'halted' }
  if (runtime?.status === 'failed') return { render: false, reason: 'script_failed' }
  const npa = effectiveNpa(runtime?.npa, npaFor(gate.personalised))
  if (npa === 'halt') return { render: false, reason: 'personalisation_changed' }
  return { render: true, mode: 'adsense', unitId, npa }
}

/** The page-level non-personalised flag is set once, before the first ad
 * request, and cannot change afterwards. A later request may only be as
 * strict or stricter: once non-personalised, always non-personalised; once
 * personalised (or left to Google), a later withdrawal stops advertising
 * for the rest of the page view. */
export function effectiveNpa(locked, wanted) {
  if (locked === undefined) return wanted
  if (locked === true) return true
  if (locked === wanted) return wanted
  return 'halt'
}

/**
 * The one AdSense loader for this page load. Injected window/document so it
 * runs in tests without a browser and without any network.
 */
export function createAdsenseLoader({ win = window, doc = document, nonce = () => undefined } = {}) {
  let status = 'idle' // idle | loading | ready | failed
  let halted = false
  let publisherId = null
  let npa // undefined until the first ad request
  let snapshot = null
  const pushed = new WeakSet()
  const listeners = new Set()

  function notify() {
    snapshot = null
    listeners.forEach((fn) => {
      try {
        fn()
      } catch {
        /* one listener must not break the others */
      }
    })
  }

  function queue() {
    win.adsbygoogle = win.adsbygoogle || []
    return win.adsbygoogle
  }

  return {
    getSnapshot() {
      if (!snapshot) snapshot = { status, halted, npa, publisherId }
      return snapshot
    },
    subscribe(fn) {
      listeners.add(fn)
      return () => listeners.delete(fn)
    },
    /** Inserts Google's loader once. Only ever called for a unit that is
     * about to render (eligible, consented, live mode, unit ID set). */
    load(id) {
      if (halted || status !== 'idle' || typeof id !== 'string' || !PUBLISHER_PATTERN.test(id)) return false
      publisherId = id
      const existing = doc.querySelector?.(`script[src^="${ADSENSE_SCRIPT}"]`)
      if (existing) {
        // Already on the page (a hot reload in development): never twice.
        status = 'ready'
        notify()
        return true
      }
      status = 'loading'
      const script = doc.createElement('script')
      script.async = true
      script.src = `${ADSENSE_SCRIPT}?client=${encodeURIComponent(id)}`
      script.crossOrigin = 'anonymous'
      const value = nonce()
      if (value) script.nonce = value
      script.dataset.wsfAdsense = 'loader'
      script.onload = () => {
        if (status === 'loading') status = 'ready'
        notify()
      }
      // Blocked, offline or refused: no retry, no ads for this page view.
      script.onerror = () => {
        status = 'failed'
        notify()
      }
      doc.head.appendChild(script)
      notify()
      return true
    },
    /** One ad request for one freshly mounted <ins>. Returns true when the
     * request was queued. */
    push(ins, { npa: wanted } = {}) {
      if (halted || status === 'failed' || status === 'idle' || !ins) return false
      if (pushed.has(ins) || ins.getAttribute?.('data-adsbygoogle-status') || ins.dataset?.wsfPushed) return false
      if (ins.getAttribute?.('data-ad-client') !== publisherId) return false
      const next = effectiveNpa(npa, wanted)
      if (next === 'halt') {
        this.halt()
        return false
      }
      if (npa === undefined) {
        npa = next
        if (next === true) queue().requestNonPersonalizedAds = 1
        else if (next === false) queue().requestNonPersonalizedAds = 0
      }
      try {
        pushed.add(ins)
        if (ins.dataset) ins.dataset.wsfPushed = 'true'
        queue().push({})
        notify()
        return true
      } catch {
        // Google's tag throws a TagError for a unit it cannot fill.
        return false
      }
    },
    /** Emergency switch, advertising off, consent withdrawn: no further ad
     * request for the rest of this page view. Units already shown are
     * removed by their components; a script that already ran stays in
     * memory until the next full page load (it cannot be unloaded). */
    halt() {
      if (halted) return
      halted = true
      if (status !== 'idle') queue().pauseAdRequests = 1
      notify()
    },
  }
}

let pageLoader = null

/** The page's one loader, created the first time a placement needs it. */
export function adsenseLoader() {
  if (!pageLoader) pageLoader = createAdsenseLoader({ win: window, doc: document, nonce: () => readCspNonce(document) })
  return pageLoader
}
