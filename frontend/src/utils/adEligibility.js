// AdSense Phase 3: advertising eligibility in the browser.
//
// The SERVER decides who may see advertising on which page (backend
// app/services/ad_eligibility.py, GET /api/v1/ads/eligibility): the site
// switches, the page, the content and the viewer's own Circle membership or
// purchase. Nothing here re-derives membership, reads it from storage or
// guesses it from the route. The browser only adds what the server cannot
// know (cookie consent, Global Privacy Control, Google's consent message)
// and decides WHEN to ask, so that:
//   - nothing is requested while advertising is off (public settings carry
//     `advertising` only while it is switched on);
//   - nothing is shown while the session is still being restored, while a
//     sign-in or sign-out is settling, or while an answer is in flight: an
//     active Circle member never sees an ad flash before their status loads;
//   - every unknown (error, offline, stale answer, unknown consent) means
//     no advertising.
// Phase 3 rendered no ad unit; Phase 4 units live in utils/adsense.js.

import { isSensitivePath } from './sensitivePaths.js'
import { ACTIVE_SLOTS, PUBLISHER_PATTERN, UNIT_PATTERN } from './adsense.js'
import { US_PRIVACY_ALLOWS } from './adConsent.js'

export const NO_ADS = Object.freeze({ eligible: false, reason: 'unknown' })
export const ANSWER_TTL_MS = 60_000 // a membership change is picked up within a minute anyway
export const FAILURE_TTL_MS = 15_000 // a failed check is retried on a later page view

// Query keys that can carry a secret or private order state (emailed links,
// payment callbacks). A page whose URL has one never carries advertising.
const SECRET_QUERY_KEYS = ['token', 'access', 'access_token', 'reference', 'trxref', 'code', 'key', 'signature', 'email', 'order']
const PRIVATE_PREFIXES = ['/admin', '/account', '/login', '/register', '/forgot-password', '/change-password', '/checkout', '/purchases', '/circle', '/learning', '/resources', '/shop', '/submit', '/nominate']

/** False for any URL that must never carry advertising whatever the
 * server says: sensitive and private paths, URLs carrying a token. */
export function isAdSafeLocation(location) {
  const pathname = location?.pathname || ''
  if (!pathname || isSensitivePath(pathname)) return false
  if (PRIVATE_PREFIXES.some((p) => pathname === p || pathname.startsWith(`${p}/`))) return false
  const params = new URLSearchParams(location?.search || '')
  for (const key of params.keys()) {
    if (SECRET_QUERY_KEYS.includes(key.toLowerCase())) return false
  }
  const hash = (location?.hash || '').replace(/^#/, '')
  if (hash.includes('=') || hash.length > 80) return false
  return true
}

/** The public settings flag (present only while advertising is switched
 * on), or null. */
export function mapAdvertising(raw) {
  if (raw?.active !== true) return null
  // Phase 4: live mode also carries the publisher ID and the unit IDs of the
  // active placements. Anything malformed counts as test mode / no unit.
  const publisherId = typeof raw.publisherId === 'string' && PUBLISHER_PATTERN.test(raw.publisherId) ? raw.publisherId : null
  const testMode = raw.testMode !== false || !publisherId
  const slots = {}
  for (const key of ACTIVE_SLOTS) {
    const value = raw.slots?.[key]
    slots[key] = !testMode && typeof value === 'string' && UNIT_PATTERN.test(value) ? value : ''
  }
  return { active: true, testMode, publisherId: testMode ? null : publisherId, slots }
}

/**
 * Consent half of the decision (AdSense Phase 5). Advertising is requested
 * only with a positive, known answer; everything else withholds it:
 *   - no cookie choice yet                          consent_pending
 *   - Global Privacy Control (WSF treats it as a
 *     Marketing rejection everywhere)               gpc_opt_out
 *   With Google's consent message (cmp.configured):
 *   - tag failed to load                            cmp_failed
 *   - TCF applies (EEA, UK, Switzerland): Google's
 *     message decides personalisation               allowed, personalised 'google'
 *   - TCF applicability unknown                     cmp_pending
 *   - TCF does not apply: the US state answer must
 *     be known (gdprApplies false is NOT permission):
 *       pending / unavailable                       us_privacy_pending / us_privacy_unavailable
 *       opted out (sale, sharing, targeted ads)     us_opt_out
 *       otherwise WSF's Marketing choice            marketing_declined, or allowed (personalised true)
 *   Without Google's message: WSF's Marketing choice decides, and the result
 *   carries cmpOff so live AdSense units never render (utils/adsense.js
 *   resolveAdRender: Google requires a certified CMP in the EEA, the UK and
 *   Switzerland, and without it WSF cannot tell where the visitor is).
 * No path produces WSF-requested non-personalised or restricted ads: an
 * opt-out or a refusal means no ad request at all.
 * consent: the cookie-consent snapshot {decided, gpc, marketing}.
 * cmp: {configured, failed, gdprApplies, usPrivacy} for Google's message.
 */
export function adConsentGate({ consent, cmp } = {}) {
  if (!consent?.decided) return { allowed: false, reason: 'consent_pending' }
  if (consent.gpc) return { allowed: false, reason: 'gpc_opt_out' }
  if (cmp?.configured) {
    if (cmp.failed) return { allowed: false, reason: 'cmp_failed' }
    if (cmp.gdprApplies === true) return { allowed: true, personalised: 'google' }
    if (cmp.gdprApplies !== false) return { allowed: false, reason: 'cmp_pending' }
    if (cmp.usPrivacy === 'opted_out') return { allowed: false, reason: 'us_opt_out' }
    if (cmp.usPrivacy === 'pending') return { allowed: false, reason: 'us_privacy_pending' }
    if (!US_PRIVACY_ALLOWS.includes(cmp.usPrivacy)) return { allowed: false, reason: 'us_privacy_unavailable' }
    if (consent.marketing !== true) return { allowed: false, reason: 'marketing_declined' }
    return { allowed: true, personalised: true }
  }
  if (consent.marketing !== true) return { allowed: false, reason: 'marketing_declined' }
  return { allowed: true, personalised: true, cmpOff: true }
}

/** Who is asking, as a cache key: never a membership state. */
export function viewerKey(userId) {
  return userId === null || userId === undefined ? 'anon' : `u:${userId}`
}

/**
 * The decision to render with, from everything the hook knows. Pure.
 * entry: the store's cached answer for this viewer+page, or undefined.
 */
export function resolveAdDecision({ active, sessionChecked, safeLocation, viewer, foreignSignIn, entry }) {
  if (!active) return { eligible: false, reason: 'advertising_off' }
  if (!safeLocation) return { eligible: false, reason: 'page_excluded' }
  if (!sessionChecked) return { eligible: false, reason: 'session_pending' }
  if (foreignSignIn && viewer === 'anon') return { eligible: false, reason: 'viewer_unresolved' }
  if (!entry || entry.status !== 'ready') return { eligible: false, reason: 'loading' }
  return entry.decision?.eligible === true ? entry.decision : { eligible: false, reason: entry.decision?.reason || 'unknown' }
}

function sanitizeDecision(raw) {
  if (!raw || typeof raw !== 'object') return NO_ADS
  return {
    eligible: raw.eligible === true,
    reason: typeof raw.reason === 'string' ? raw.reason : 'unknown',
    testMode: raw.testMode !== false,
  }
}

/** Cache of server answers keyed by viewer+page, with in-flight dedupe,
 * an epoch that discards answers started before an invalidation, and
 * listeners for React (useSyncExternalStore). */
export function createAdEligibilityStore({ fetcher, now = () => Date.now() } = {}) {
  const entries = new Map()
  const inflight = new Map()
  const listeners = new Set()
  let epoch = 0

  const emit = () => listeners.forEach((fn) => {
    try {
      fn()
    } catch {
      /* one listener must not break the others */
    }
  })
  const keyOf = ({ viewer, kind, slug }) => `${viewer}|${kind}|${slug}`

  function fresh(entry) {
    if (!entry || entry.status !== 'ready') return false
    return now() - entry.at < (entry.failed ? FAILURE_TTL_MS : ANSWER_TTL_MS)
  }

  return {
    keyOf,
    get(key) {
      return entries.get(key)
    },
    subscribe(fn) {
      listeners.add(fn)
      return () => listeners.delete(fn)
    },
    /** Asks the server unless a fresh answer or a request is already there. */
    request(page) {
      const key = keyOf(page)
      if (fresh(entries.get(key)) || inflight.has(key)) return inflight.get(key) || Promise.resolve(entries.get(key))
      const started = epoch
      if (!entries.has(key)) entries.set(key, { status: 'loading' })
      const run = Promise.resolve()
        .then(() => fetcher({ kind: page.kind, slug: page.slug }))
        .then(
          (raw) => ({ status: 'ready', decision: sanitizeDecision(raw), at: now() }),
          () => ({ status: 'ready', decision: { eligible: false, reason: 'network_error' }, at: now(), failed: true }),
        )
        .then((entry) => {
          inflight.delete(key)
          if (started !== epoch) return entries.get(key) // invalidated meanwhile: drop it
          entries.set(key, entry)
          emit()
          return entry
        })
      inflight.set(key, run)
      emit()
      return run
    },
    /** Forget everything (sign-in, sign-out, membership change). Answers
     * already in flight are discarded when they arrive. */
    invalidate() {
      epoch += 1
      entries.clear()
      inflight.clear()
      emit()
    },
  }
}

// Other tabs of this browser share the refresh cookie but not this tab's
// memory. A sign-in, sign-out or membership change in one tab tells the
// others to drop their answers; a tab that is still anonymous after another
// tab signed in shows no advertising until it has its own session.
export const TAB_CHANNEL = 'wsf-ad-eligibility'

export function createAdTabSync({ store, channel, onForeignSignIn = () => {} }) {
  let foreignSignIn = false
  const handle = (type) => {
    if (type === 'signed-in') {
      foreignSignIn = true
      onForeignSignIn()
    }
    if (type === 'signed-in' || type === 'signed-out' || type === 'membership-changed') store.invalidate()
  }
  if (channel) {
    channel.onmessage = (event) => handle(event?.data?.type)
  }
  return {
    get foreignSignIn() {
      return foreignSignIn
    },
    /** This tab has its own session now: the flag no longer applies. */
    ownSessionChanged(viewer) {
      if (viewer !== 'anon' && foreignSignIn) {
        foreignSignIn = false
        onForeignSignIn()
      }
    },
    announce(type) {
      store.invalidate()
      try {
        channel?.postMessage({ type })
      } catch {
        /* a closed channel only loses the cross-tab hint */
      }
    },
  }
}
