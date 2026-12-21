import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { FRESH_MS, POLL_MS, createAdStatusStore, statusAllows } from './adStatus.js'
import { resolveAdRender } from './adsense.js'

// AdSense Phase 5 follow-up: the open-page switch check. Fake clock, timers,
// document and network: no request leaves the test.

function env({ answers = [] } = {}) {
  let t = 1_000_000
  let seq = 0
  const timers = new Map()
  const docListeners = new Map()
  const winListeners = new Map()
  const calls = []
  const queue = [...answers]
  const doc = {
    visibilityState: 'visible',
    addEventListener: (type, fn) => docListeners.set(type, fn),
    removeEventListener: (type) => docListeners.delete(type),
  }
  const win = {
    addEventListener: (type, fn) => winListeners.set(type, fn),
    removeEventListener: (type) => winListeners.delete(type),
  }
  const fetcher = () => {
    calls.push(t)
    const next = queue.length ? queue.shift() : { active: true }
    return next instanceof Error ? Promise.reject(next) : Promise.resolve(next)
  }
  const store = createAdStatusStore({
    fetcher,
    now: () => t,
    setTimer: (fn, ms) => {
      seq += 1
      timers.set(seq, { fn, due: t + ms })
      return seq
    },
    clearTimer: (id) => timers.delete(id),
    doc,
    win,
  })
  const flush = () => new Promise((r) => setTimeout(r, 0))
  async function advance(ms) {
    const until = t + ms
    for (;;) {
      const due = [...timers.entries()].filter(([, v]) => v.due <= until).sort((a, b) => a[1].due - b[1].due)[0]
      if (!due) break
      t = due[1].due
      timers.delete(due[0])
      due[1].fn()
      await flush()
    }
    t = until
    await flush()
  }
  async function setVisible(v) {
    doc.visibilityState = v ? 'visible' : 'hidden'
    docListeners.get('visibilitychange')?.()
    await flush()
  }
  return { store, calls, queue, timers, docListeners, winListeners, advance, flush, setVisible, now: () => t }
}

const snap = (e) => e.store.getSnapshot()

test('nothing is requested until a placement is ready to show an ad', async () => {
  const e = env()
  await e.advance(10 * POLL_MS)
  assert.equal(e.calls.length, 0)
  assert.deepEqual(snap(e), { state: 'unknown', fresh: false, offGen: 0 })
  assert.equal(statusAllows(snap(e), null), false)
})

test('a placement asks at once, then once a minute while visible; stops when released', async () => {
  const e = env()
  const release = e.store.watch()
  await e.flush()
  assert.equal(e.calls.length, 1)
  assert.equal(snap(e).state, 'on')
  assert.equal(snap(e).fresh, true)
  await e.advance(POLL_MS * 3)
  assert.equal(e.calls.length, 4)
  release()
  release() // idempotent
  await e.advance(POLL_MS * 5)
  assert.equal(e.calls.length, 4)
  assert.equal(e.docListeners.size, 0)
  assert.equal(e.winListeners.size, 0)
})

test('several placements share one request stream', async () => {
  const e = env()
  const a = e.store.watch()
  const b = e.store.watch()
  const c = e.store.watch()
  await e.flush()
  assert.equal(e.calls.length, 1)
  await e.advance(POLL_MS)
  assert.equal(e.calls.length, 2)
  a()
  b()
  await e.advance(POLL_MS)
  assert.equal(e.calls.length, 3)
  c()
})

test('emergency during an open page: the next check turns it off and stays off', async () => {
  const e = env({ answers: [{ active: true }, { active: false }] })
  e.store.watch()
  await e.flush()
  const on = snap(e)
  assert.equal(statusAllows(on, null), true)
  const admitted = on.offGen
  await e.advance(POLL_MS)
  const off = snap(e)
  assert.equal(off.state, 'off')
  assert.equal(off.offGen, on.offGen + 1)
  // An already-admitted unit is removed too.
  assert.equal(statusAllows(off, admitted), false)
  assert.equal(statusAllows(off, off.offGen), false)
})

test('shutdown latency for a visible tab is at most one poll interval', async () => {
  const e = env({ answers: [{ active: true }] })
  e.store.watch()
  await e.flush()
  e.queue.push({ active: false }) // emergency saved right after the first check
  await e.advance(POLL_MS - 1)
  assert.equal(snap(e).state, 'on')
  await e.advance(1)
  assert.equal(snap(e).state, 'off')
})

test('failed, non-2xx-like or malformed answers count as off', async () => {
  for (const bad of [new Error('offline'), null, {}, { active: 'true' }, { active: 1 }, 'on']) {
    const e = env({ answers: [bad] })
    e.store.watch()
    await e.flush()
    assert.equal(snap(e).state, 'off', JSON.stringify(String(bad)))
    assert.equal(statusAllows(snap(e), 0), false)
  }
})

test('after a failure the check keeps running and a later "on" admits NEW units only when fresh', async () => {
  const e = env({ answers: [new Error('offline'), { active: true }] })
  e.store.watch()
  await e.flush()
  const off = snap(e)
  assert.equal(off.state, 'off')
  await e.advance(POLL_MS)
  const on = snap(e)
  assert.equal(on.state, 'on')
  assert.equal(on.offGen, off.offGen) // same generation: the next off bumps it
  assert.equal(statusAllows(on, null), true)
})

test('background tab: no requests while hidden; resumed tab re-checks at once', async () => {
  const e = env({ answers: [{ active: true }] })
  e.store.watch()
  await e.flush()
  assert.equal(e.calls.length, 1)
  await e.setVisible(false)
  await e.advance(POLL_MS * 30)
  assert.equal(e.calls.length, 1, 'hidden tabs do not poll')
  // Gone stale while hidden: no NEW unit may mount on it...
  assert.equal(snap(e).fresh, false)
  assert.equal(statusAllows(snap(e), null), false)
  // ...but a unit already shown is kept until the answer arrives.
  assert.equal(statusAllows(snap(e), 0), true)
  e.queue.push({ active: false }) // emergency used while the tab was hidden
  await e.setVisible(true)
  assert.equal(e.calls.length, 2, 'immediate check on return')
  assert.equal(snap(e).state, 'off')
  assert.equal(statusAllows(snap(e), 0), false)
})

test('a quickly resumed tab with a fresh answer does not ask again early', async () => {
  const e = env()
  e.store.watch()
  await e.flush()
  await e.advance(10_000)
  await e.setVisible(false)
  await e.setVisible(true)
  assert.equal(e.calls.length, 1)
  await e.advance(POLL_MS)
  assert.equal(e.calls.length, 2)
})

test('coming back online re-checks', async () => {
  const e = env()
  e.store.watch()
  await e.flush()
  e.winListeners.get('online')()
  await e.flush()
  assert.equal(e.calls.length, 2)
})

test('a fresh "on" goes stale on its own (cached state cannot keep ads indefinitely)', async () => {
  const e = env()
  e.store.seed({ eligible: true })
  assert.equal(snap(e).fresh, true)
  await e.advance(FRESH_MS)
  assert.equal(snap(e).state, 'on')
  assert.equal(snap(e).fresh, false)
  assert.equal(statusAllows(snap(e), null), false)
})

test('SPA navigation: a fresh eligibility answer seeds the status; a stale one makes new units wait', async () => {
  const e = env({ answers: [{ active: false }] })
  // Article A: eligible answer -> fresh "on", no extra status request.
  e.store.seed({ eligible: true })
  const release = e.store.watch()
  await e.flush()
  assert.equal(e.calls.length, 0)
  release()
  // Navigate around for a while with no placement: no requests.
  await e.advance(POLL_MS * 2)
  assert.equal(e.calls.length, 0)
  // Article B reuses a cached eligibility answer (no seed): the status is
  // stale, so the unit waits for a fresh check, which says emergency off.
  assert.equal(statusAllows(snap(e), null), false)
  e.store.watch()
  await e.flush()
  assert.equal(e.calls.length, 1)
  assert.equal(snap(e).state, 'off')
})

test('an eligibility answer saying advertising or emergency off turns it off', () => {
  for (const reason of ['advertising_off', 'emergency_off', 'no_publisher']) {
    const e = env()
    e.store.seed({ eligible: true })
    e.store.seed({ eligible: false, reason })
    assert.equal(snap(e).state, 'off', reason)
  }
  const e = env()
  e.store.seed({ eligible: true })
  e.store.seed({ eligible: false, reason: 'member_ad_free' }) // says nothing about the site
  assert.equal(snap(e).state, 'on')
})

test('an older status answer cannot overwrite a newer seed', async () => {
  let resolve
  const store = createAdStatusStore({
    fetcher: () => new Promise((r) => (resolve = r)),
    setTimer: () => 0,
    clearTimer: () => {},
    doc: null,
    win: null,
  })
  store.check()
  await new Promise((r) => setTimeout(r, 0)) // request now in flight
  store.seed({ eligible: false, reason: 'emergency_off' })
  resolve({ active: true })
  await new Promise((r) => setTimeout(r, 0))
  assert.equal(store.getSnapshot().state, 'off')
})

test('resolveAdRender withholds every unit unless the status says on', () => {
  const base = {
    config: { active: true, testMode: true, publisherId: null, slots: {} },
    decision: { eligible: true, testMode: true },
    gate: { allowed: true, personalised: true },
    slot: 'inArticle1',
    preview: true,
    runtime: { status: 'idle', halted: false },
  }
  assert.equal(resolveAdRender({ ...base, siteStatus: 'on' }).render, true)
  assert.deepEqual(resolveAdRender({ ...base, siteStatus: 'off' }), { render: false, reason: 'status_off' })
  assert.deepEqual(resolveAdRender({ ...base, siteStatus: 'pending' }), { render: false, reason: 'status_pending' })
  assert.deepEqual(resolveAdRender({ ...base }), { render: false, reason: 'status_pending' })
})

test('the status request carries no credentials, token or identifier', () => {
  const src = readFileSync(new URL('../api/ads.js', import.meta.url), 'utf8')
  const fn = src.slice(src.indexOf('export async function fetchAdStatus'), src.indexOf('export const adStatusStore'))
  assert.match(fn, /credentials: 'omit'/)
  assert.match(fn, /cache: 'no-store'/)
  assert.doesNotMatch(fn, /Authorization|apiClient\.get|localStorage|cookie/i)
  assert.match(src, /adStatusStore\.seed\(data\)/)
})

test('AdPlacement uses the status for rendering and for halting Google\'s loader', () => {
  const src = readFileSync(new URL('../components/ads/AdPlacement.jsx', import.meta.url), 'utf8')
  assert.match(src, /statusAllows\(status, admitted\)/)
  assert.match(src, /SITE_OFF_REASONS\.includes\(decision\.reason\) \|\| status\.state === 'off'/)
  assert.match(src, /wantsAd \? adStatusStore\.watch\(\) : undefined/)
})
