import { test } from 'node:test'
import assert from 'node:assert/strict'
import { ADSENSE_SCRIPT, createAdsenseLoader, effectiveNpa, npaFor, resolveAdRender } from './adsense.js'

// Fictional publisher and unit IDs only.
const PUB = 'ca-pub-0000000000000001'
const LIVE = { active: true, testMode: false, publisherId: PUB, slots: { inArticle1: '1111111111', inArticle2: '2222222222', sidebar: '' } }
const TEST = { active: true, testMode: true, publisherId: null, slots: { inArticle1: '', inArticle2: '', sidebar: '' } }
const OK = { eligible: true, reason: 'eligible', testMode: false }
const OK_TEST = { eligible: true, reason: 'eligible', testMode: true }
const YES = { allowed: true, personalised: true }
const NO_PERS = { allowed: true, personalised: false }
const IDLE = { status: 'idle', halted: false, npa: undefined }

const base = { config: LIVE, decision: OK, gate: YES, slot: 'inArticle1', preview: false, runtime: IDLE, siteStatus: 'on' }
const render = (over) => resolveAdRender({ ...base, ...over })

// --- Render decision -------------------------------------------------------------------------

test('live mode, eligible, consented, unit ID set: Google ad code', () => {
  assert.deepEqual(render(), { render: true, mode: 'adsense', unitId: '1111111111', npa: false })
  assert.deepEqual(render({ gate: NO_PERS }), { render: true, mode: 'adsense', unitId: '1111111111', npa: true })
  assert.equal(render({ gate: { allowed: true, personalised: 'google' } }).npa, null)
})

test('advertising off: nothing', () => {
  assert.deepEqual(render({ config: null }), { render: false, reason: 'advertising_off' })
  assert.deepEqual(render({ config: undefined }), { render: false, reason: 'advertising_off' })
})

test('every server refusal is honoured (members, purchases, sponsored, excluded, emergency)', () => {
  for (const reason of ['ad_free_member', 'purchased_content', 'sponsored', 'editor_excluded', 'emergency_off', 'advertising_off', 'session_pending', 'loading', 'page_excluded']) {
    assert.deepEqual(render({ decision: { eligible: false, reason } }), { render: false, reason })
  }
})

test('consent missing, rejected-and-pending or CMP failed: nothing', () => {
  for (const reason of ['consent_pending', 'cmp_failed', 'cmp_pending', 'gpc_opt_out', 'marketing_declined', 'us_opt_out', 'us_privacy_pending', 'us_privacy_unavailable']) {
    assert.deepEqual(render({ gate: { allowed: false, reason } }), { render: false, reason })
  }
})

test('listing and unknown placements never render', () => {
  assert.equal(render({ slot: 'listing' }).reason, 'placement_inactive')
  assert.equal(render({ slot: 'anchor' }).reason, 'placement_inactive')
})

test('missing unit ID or publisher ID: no unit (sidebar is unset here)', () => {
  assert.deepEqual(render({ slot: 'sidebar' }), { render: false, reason: 'no_unit_id' })
  assert.equal(render({ config: { ...LIVE, publisherId: null } }).reason, 'no_unit_id')
})

test('test mode: simulated for preview viewers only, never Google', () => {
  assert.deepEqual(render({ config: TEST, decision: OK_TEST }), { render: false, reason: 'test_mode' })
  assert.equal(render({ config: TEST, decision: OK_TEST, preview: true }).mode, 'simulated')
  assert.equal(render({ config: TEST, decision: OK_TEST, preview: true }).unitId, null)
  // Fresher server answer still says test mode: simulate even if settings said live.
  assert.equal(render({ decision: OK_TEST, preview: true }).mode, 'simulated')
  assert.equal(render({ decision: OK_TEST }).reason, 'test_mode')
  // Simulated units still obey eligibility and consent.
  assert.equal(render({ config: TEST, decision: { eligible: false, reason: 'ad_free_member' }, preview: true }).render, false)
  assert.equal(render({ config: TEST, decision: OK_TEST, gate: { allowed: false, reason: 'consent_pending' }, preview: true }).render, false)
})

test('halted, failed script, or personalisation changed: no new units', () => {
  assert.equal(render({ runtime: { ...IDLE, halted: true } }).reason, 'halted')
  assert.equal(render({ runtime: { ...IDLE, status: 'failed' } }).reason, 'script_failed')
  assert.equal(render({ runtime: { ...IDLE, status: 'ready', npa: false }, gate: NO_PERS }).reason, 'personalisation_changed')
  assert.equal(render({ runtime: { ...IDLE, status: 'ready', npa: true }, gate: YES }).npa, true) // stays non-personalised
})

test('non-personalised flag only ever gets stricter', () => {
  assert.equal(npaFor(true), false)
  assert.equal(npaFor(false), true)
  assert.equal(npaFor(undefined), true)
  assert.equal(npaFor('google'), null)
  assert.equal(effectiveNpa(undefined, false), false)
  assert.equal(effectiveNpa(true, false), true)
  assert.equal(effectiveNpa(false, false), false)
  assert.equal(effectiveNpa(false, true), 'halt')
  assert.equal(effectiveNpa(null, true), 'halt')
  assert.equal(effectiveNpa(null, null), null)
})

// --- Loader (fake DOM, no network) -----------------------------------------------------------

function fakeDom({ existing = false } = {}) {
  const appended = []
  const doc = {
    head: { appendChild: (el) => appended.push(el) },
    createElement: (tag) => ({ tag, dataset: {} }),
    querySelector: (sel) => (existing && sel.includes(ADSENSE_SCRIPT) ? {} : null),
  }
  return { doc, win: {}, appended }
}

function fakeIns(client = PUB) {
  const attrs = { 'data-ad-client': client }
  return { dataset: {}, getAttribute: (k) => attrs[k] ?? null, setAttribute: (k, v) => (attrs[k] = v) }
}

test('script inserted once, async, anonymous CORS, with the page nonce', () => {
  const { doc, win, appended } = fakeDom()
  const loader = createAdsenseLoader({ doc, win, nonce: () => 'N0NCE' })
  assert.equal(loader.load(PUB), true)
  assert.equal(loader.load(PUB), false)
  assert.equal(appended.length, 1)
  const s = appended[0]
  assert.equal(s.src, `${ADSENSE_SCRIPT}?client=${PUB}`)
  assert.equal(s.async, true)
  assert.equal(s.crossOrigin, 'anonymous')
  assert.equal(s.nonce, 'N0NCE')
  assert.equal(loader.getSnapshot().status, 'loading')
  s.onload()
  assert.equal(loader.getSnapshot().status, 'ready')
})

test('invalid publisher ID: nothing loaded', () => {
  const { doc, win, appended } = fakeDom()
  const loader = createAdsenseLoader({ doc, win })
  for (const bad of ['', 'ca-pub-1', 'pub-0000000000000001', null, 'ca-pub-0000000000000001"><script>']) assert.equal(loader.load(bad), false)
  assert.equal(appended.length, 0)
})

test('an existing loader tag is reused, never duplicated', () => {
  const { doc, win, appended } = fakeDom({ existing: true })
  const loader = createAdsenseLoader({ doc, win })
  assert.equal(loader.load(PUB), true)
  assert.equal(appended.length, 0)
  assert.equal(loader.getSnapshot().status, 'ready')
})

test('script load failure: failed for the page view, no retry, no pushes', () => {
  const { doc, win, appended } = fakeDom()
  const loader = createAdsenseLoader({ doc, win })
  loader.load(PUB)
  appended[0].onerror()
  assert.equal(loader.getSnapshot().status, 'failed')
  assert.equal(loader.load(PUB), false)
  assert.equal(appended.length, 1)
  assert.equal(loader.push(fakeIns()), false)
  assert.equal(win.adsbygoogle, undefined)
})

test('one push per unit; non-personalised flag set before the first request', () => {
  const { doc, win } = fakeDom()
  const loader = createAdsenseLoader({ doc, win })
  const ins = fakeIns()
  assert.equal(loader.push(ins, { npa: true }), false) // not loaded yet
  loader.load(PUB)
  assert.equal(loader.push(ins, { npa: true }), true)
  assert.equal(win.adsbygoogle.requestNonPersonalizedAds, 1)
  assert.equal(win.adsbygoogle.length, 1)
  assert.equal(loader.push(ins, { npa: true }), false) // same unit: never twice
  const filled = fakeIns()
  filled.setAttribute('data-adsbygoogle-status', 'done')
  assert.equal(loader.push(filled, { npa: true }), false) // Google already filled it
  assert.equal(loader.push(fakeIns('ca-pub-0000000000000002'), { npa: true }), false) // other publisher
  assert.equal(loader.push(fakeIns(), { npa: true }), true)
  assert.equal(win.adsbygoogle.length, 2)
})

test('personalised: flag 0; TCF region: flag left to Google', () => {
  const a = fakeDom()
  const one = createAdsenseLoader({ doc: a.doc, win: a.win })
  one.load(PUB)
  one.push(fakeIns(), { npa: false })
  assert.equal(a.win.adsbygoogle.requestNonPersonalizedAds, 0)
  const b = fakeDom()
  const two = createAdsenseLoader({ doc: b.doc, win: b.win })
  two.load(PUB)
  two.push(fakeIns(), { npa: null })
  assert.equal('requestNonPersonalizedAds' in b.win.adsbygoogle, false)
})

test('consent withdrawn after personalised ads: halts, pauses requests', () => {
  const { doc, win } = fakeDom()
  const loader = createAdsenseLoader({ doc, win })
  loader.load(PUB)
  loader.push(fakeIns(), { npa: false })
  assert.equal(loader.push(fakeIns(), { npa: true }), false)
  assert.equal(loader.getSnapshot().halted, true)
  assert.equal(win.adsbygoogle.pauseAdRequests, 1)
  assert.equal(win.adsbygoogle.length, 1)
})

test('emergency halt: no further load or push; listeners told once per change', () => {
  const { doc, win, appended } = fakeDom()
  const loader = createAdsenseLoader({ doc, win })
  let calls = 0
  const off = loader.subscribe(() => (calls += 1))
  loader.load(PUB)
  loader.halt()
  loader.halt()
  assert.equal(win.adsbygoogle.pauseAdRequests, 1)
  assert.equal(loader.push(fakeIns()), false)
  assert.equal(loader.load(PUB), false)
  assert.equal(appended.length, 1)
  assert.equal(calls, 2) // load + halt
  off()
  appended[0].onload()
  assert.equal(calls, 2)
})

test('halt before any load contacts nothing and creates no queue', () => {
  const { doc, win, appended } = fakeDom()
  const loader = createAdsenseLoader({ doc, win })
  loader.halt()
  assert.equal(win.adsbygoogle, undefined)
  assert.equal(loader.load(PUB), false)
  assert.equal(appended.length, 0)
})

test('a throwing push (Google TagError) is contained', () => {
  const { doc, win } = fakeDom()
  const loader = createAdsenseLoader({ doc, win })
  loader.load(PUB)
  win.adsbygoogle = { push: () => { throw new Error('TagError') } }
  assert.equal(loader.push(fakeIns(), { npa: true }), false)
})

test('snapshot is stable between changes (useSyncExternalStore)', () => {
  const { doc, win } = fakeDom()
  const loader = createAdsenseLoader({ doc, win })
  assert.equal(loader.getSnapshot(), loader.getSnapshot())
  const before = loader.getSnapshot()
  loader.load(PUB)
  assert.notEqual(loader.getSnapshot(), before)
})

test('Phase 5: live AdSense units require Google\'s consent message; simulations do not contact Google', () => {
  const gate = { allowed: true, personalised: true, cmpOff: true }
  assert.deepEqual(render({ gate }), { render: false, reason: 'cmp_required' })
  const config = { active: true, testMode: true, publisherId: null, slots: {} }
  assert.equal(render({ gate, config, preview: true }).mode, 'simulated')
})
