// AdSense Phase 5 follow-up: the site-wide advertising switch for pages that
// are already open (Studio's master switch and emergency switch).
//
// The server re-decides eligibility on every eligibility request, but an
// open article only asks again when its cached answer expires and the tab
// becomes visible. This store closes that gap with GET /api/v1/ads/status
// ({active}: the same answer for every visitor, sent without credentials,
// Cache-Control: no-store):
//
//   - It runs only while a placement is ready to show an ad (eligible AND
//     consented) and stops when the last one goes away: no requests for
//     Circle members, excluded pages, refused consent or advertising off.
//   - While the page is visible it asks every POLL_MS (one tiny request per
//     open tab per minute); a hidden tab asks nothing (and browsers throttle
//     its timers anyway). When the tab becomes visible again it asks at once
//     if the last answer is older than POLL_MS, and the browser coming back
//     online does the same.
//   - "on" counts only while FRESH (younger than FRESH_MS). A NEW unit
//     (first render, SPA navigation, a resumed tab) mounts only on a fresh
//     "on"; a unit already on screen stays while the answer is merely stale
//     and an answer is on its way, and is removed as soon as the answer is
//     "off". Units are never re-requested by this store.
//   - "off", a failed request, a non-2xx answer or a malformed body all
//     mean OFF: units are removed and AdPlacement halts Google's loader for
//     the rest of the page view (live units are never re-requested; only
//     simulated test-mode units can come back on a later "on").
//   - A fresh eligibility answer saying eligible counts as a fresh "on"
//     (the server checked the same switches), and one saying advertising is
//     off counts as "off", so most page views need no extra request.
//
// No identifier, cookie or storage is used. Shutdown latency for an open,
// visible tab: at most POLL_MS plus one request (timers may run late on a
// busy device); a background tab: on return, within one request. Ads
// already served, and requests already sent to Google, cannot be undone.

import { SITE_OFF_REASONS } from './adsense.js'

export const POLL_MS = 60_000
export const FRESH_MS = 75_000 // a little slack for late timers

const OFF_SNAPSHOT = Object.freeze({ state: 'unknown', fresh: false, offGen: 0 })

export function createAdStatusStore({
  fetcher,
  now = () => Date.now(),
  setTimer = (fn, ms) => setTimeout(fn, ms),
  clearTimer = (id) => clearTimeout(id),
  doc = typeof document !== 'undefined' ? document : null,
  win = typeof window !== 'undefined' ? window : null,
} = {}) {
  let state = 'unknown' // unknown | on | off
  let at = 0 // when the last answer arrived
  let offGen = 0 // +1 every time the status turns off
  let inflight = null
  let requestSeq = 0
  let timer = null
  let expiry = null
  let watchers = 0
  let snapshot = OFF_SNAPSHOT
  const listeners = new Set()

  const visible = () => !doc || doc.visibilityState !== 'hidden'
  const isFresh = () => state === 'on' && now() - at < FRESH_MS

  function emit() {
    snapshot = { state, fresh: isFresh(), offGen }
    listeners.forEach((fn) => {
      try {
        fn()
      } catch {
        /* one listener must not break the others */
      }
    })
  }

  function set(next) {
    const wasOff = state === 'off'
    state = next
    at = now()
    if (next === 'off' && !wasOff) offGen += 1
    if (expiry !== null) clearTimer(expiry)
    expiry = null
    // Tell React when a fresh "on" goes stale, so no NEW unit mounts on it.
    if (next === 'on') expiry = setTimer(() => {
      expiry = null
      emit()
    }, FRESH_MS)
    emit()
  }

  function schedule() {
    if (timer !== null) clearTimer(timer)
    timer = null
    if (watchers > 0 && visible()) timer = setTimer(tick, POLL_MS)
  }

  function tick() {
    timer = null
    check()
  }

  /** Ask the server now (one request at a time). Any failure = off. */
  function check() {
    if (inflight) return inflight
    const seq = ++requestSeq
    inflight = Promise.resolve()
      .then(() => fetcher())
      .then(
        (data) => (data && data.active === true ? 'on' : 'off'),
        () => 'off',
      )
      .then((next) => {
        inflight = null
        if (seq === requestSeq) set(next)
        schedule()
        return next
      })
    return inflight
  }

  function stale() {
    return state !== 'on' || now() - at >= POLL_MS
  }

  function onVisibility() {
    if (!visible()) {
      if (timer !== null) clearTimer(timer)
      timer = null
      return
    }
    if (stale()) check()
    else schedule()
  }

  function onOnline() {
    if (visible()) check()
  }

  function attach() {
    doc?.addEventListener?.('visibilitychange', onVisibility)
    win?.addEventListener?.('online', onOnline)
  }

  function detach() {
    doc?.removeEventListener?.('visibilitychange', onVisibility)
    win?.removeEventListener?.('online', onOnline)
    if (timer !== null) clearTimer(timer)
    timer = null
  }

  return {
    getSnapshot() {
      return snapshot
    },
    subscribe(fn) {
      listeners.add(fn)
      return () => listeners.delete(fn)
    },
    /** A placement is ready to show an ad: keep the status current while it
     * is. Returns the release function. */
    watch() {
      watchers += 1
      if (watchers === 1) attach()
      if (!isFresh()) {
        if (visible()) check()
      } else if (timer === null) schedule()
      let released = false
      return () => {
        if (released) return
        released = true
        watchers -= 1
        if (watchers === 0) detach()
      }
    },
    /** A fresh eligibility answer from the server (same switches). */
    seed(decision) {
      if (!decision || typeof decision !== 'object') return
      if (decision.eligible === true) {
        requestSeq += 1 // an older status request must not overwrite this
        inflight = null
        set('on')
        schedule()
      } else if (SITE_OFF_REASONS.includes(decision.reason)) {
        requestSeq += 1
        inflight = null
        set('off')
      }
    },
    check,
    get watching() {
      return watchers
    },
  }
}

/**
 * May a placement render, given the status snapshot? Pure.
 *   admitted: this placement already rendered under the current status
 *   (same offGen), so a merely stale "on" keeps it; a new one needs fresh.
 */
export function statusAllows(snapshot, admitted) {
  if (!snapshot || snapshot.state !== 'on') return false
  return snapshot.fresh || admitted === snapshot.offGen
}
