import { test } from 'node:test'
import assert from 'node:assert/strict'
import { adSignals, createGoogleCmp, ensureGtag, GOOGLE_CMP_BASE } from './adConsent.js'

const PUB = 'pub-1234567890123456' // fictional

function fakeEnv({ body = true } = {}) {
  const appended = []
  const bodyChildren = []
  const timers = []
  const doc = {
    createElement: (tag) => ({ tag, dataset: {}, style: {}, setAttribute() {} }),
    head: { appendChild: (el) => appended.push(el) },
    body: body ? { appendChild: (el) => bodyChildren.push(el) } : null,
  }
  const win = { frames: {} }
  const wait = (fn) => timers.push(fn)
  const runTimers = () => {
    while (timers.length) timers.shift()()
  }
  return { win, doc, wait, appended, bodyChildren, runTimers }
}

const commands = (win) => (win.dataLayer || []).map((args) => [...args])

test('signals: unknown region sends nothing (defaults stay denied)', () => {
  assert.equal(adSignals({ marketing: true, gpc: false, gdprApplies: undefined }), null)
})

test('signals: TCF regions are left to Google, except GPC forces denial', () => {
  assert.equal(adSignals({ marketing: true, gpc: false, gdprApplies: true }), null)
  assert.deepEqual(adSignals({ marketing: false, gpc: true, gdprApplies: true }), { ad_user_data: 'denied', ad_personalization: 'denied' })
})

test('signals: elsewhere WSF Marketing consent decides; GPC is a hard no', () => {
  const granted = { ad_storage: 'granted', ad_user_data: 'granted', ad_personalization: 'granted' }
  const denied = { ad_storage: 'denied', ad_user_data: 'denied', ad_personalization: 'denied' }
  assert.deepEqual(adSignals({ marketing: true, gpc: false, gdprApplies: false }), granted)
  assert.deepEqual(adSignals({ marketing: false, gpc: false, gdprApplies: false }), denied)
  assert.deepEqual(adSignals({ marketing: true, gpc: true, gdprApplies: false }), denied)
})

test('not configured: nothing at all', () => {
  const env = fakeEnv()
  const cmp = createGoogleCmp(env)
  cmp.configure(null)
  cmp.load()
  cmp.configure('ca-pub-1234567890123456') // wrong form for the tag URL
  cmp.configure('pub-123')
  cmp.load()
  assert.equal(cmp.applySignals({ ad_storage: 'granted' }), false)
  cmp.showChoices()
  env.runTimers()
  assert.equal(env.appended.length, 0)
  assert.equal(env.bodyChildren.length, 0)
  assert.equal(env.win.dataLayer, undefined)
  assert.equal(env.win.googlefc, undefined)
})

test('configured: loads Google’s fixed tag once, denied defaults first, presence frame', () => {
  const env = fakeEnv()
  const cmp = createGoogleCmp(env)
  cmp.configure(PUB)
  cmp.load()
  cmp.load()
  assert.equal(env.appended.length, 1)
  assert.equal(env.appended[0].src, `${GOOGLE_CMP_BASE}${PUB}?ers=1`)
  assert.equal(env.appended[0].src, 'https://fundingchoicesmessages.google.com/i/pub-1234567890123456?ers=1')
  assert.equal(env.appended[0].async, true)
  assert.deepEqual(commands(env.win)[0], ['consent', 'default', {
    ad_storage: 'denied', analytics_storage: 'denied', ad_user_data: 'denied', ad_personalization: 'denied',
  }])
  assert.equal(env.bodyChildren.length, 1)
  assert.equal(env.bodyChildren[0].name, 'googlefcPresent')
  assert.ok(Array.isArray(env.win.googlefc.callbackQueue))
})

test('presence frame waits for <body>', () => {
  const env = fakeEnv({ body: false })
  const cmp = createGoogleCmp(env)
  cmp.configure(PUB)
  cmp.load()
  const children = []
  env.doc.body = { appendChild: (el) => children.push(el) }
  env.runTimers()
  assert.equal(children.length, 1)
})

test('reads gdprApplies from the TCF API and notifies', () => {
  const env = fakeEnv()
  const cmp = createGoogleCmp(env)
  let notified = 0
  cmp.onChange(() => (notified += 1))
  cmp.configure(PUB)
  notified = 0
  cmp.load()
  let callback
  env.win.__tcfapi = (cmd, version, cb) => {
    assert.equal(cmd, 'addEventListener')
    assert.equal(version, 2)
    callback = cb
  }
  env.runTimers()
  assert.equal(cmp.gdprApplies, undefined)
  callback({ gdprApplies: false }, true)
  assert.equal(cmp.gdprApplies, false)
  assert.equal(notified, 1)
  callback({ gdprApplies: false }, true)
  assert.equal(notified, 1)
  callback({ gdprApplies: true }, false) // unsuccessful call ignored
  assert.equal(cmp.gdprApplies, false)
})

test('applySignals sends one Consent Mode update per change', () => {
  const env = fakeEnv()
  const cmp = createGoogleCmp(env)
  cmp.configure(PUB)
  cmp.load()
  const granted = adSignals({ marketing: true, gpc: false, gdprApplies: false })
  assert.equal(cmp.applySignals(granted), true)
  assert.equal(cmp.applySignals({ ...granted }), false)
  assert.equal(cmp.applySignals(null), false)
  const updates = commands(env.win).filter((c) => c[1] === 'update')
  assert.deepEqual(updates, [['consent', 'update', granted]])
})

test('switched off or changed after loading: WSF stops sending signals', () => {
  const env = fakeEnv()
  const cmp = createGoogleCmp(env)
  cmp.configure(PUB)
  cmp.load()
  cmp.configure(null)
  assert.equal(cmp.active, false)
  assert.equal(cmp.applySignals({ ad_storage: 'granted' }), false)
  cmp.configure('pub-6543210987654321')
  assert.equal(cmp.active, false)
  cmp.load()
  assert.equal(env.appended.length, 1)
  cmp.configure(PUB)
  assert.equal(cmp.active, true)
})

test('showChoices queues Google’s revocation message', () => {
  const env = fakeEnv()
  const cmp = createGoogleCmp(env)
  cmp.configure(PUB)
  cmp.load()
  let shown = 0
  env.win.googlefc.showRevocationMessage = () => (shown += 1)
  cmp.showChoices()
  assert.equal(env.win.googlefc.callbackQueue.length, 1)
  env.win.googlefc.callbackQueue[0]()
  assert.equal(shown, 1)
})

test('ensureGtag reuses an existing GA4 queue without a second default', () => {
  const win = { dataLayer: [['consent', 'default', {}]], gtag: () => 'ga4' }
  assert.equal(ensureGtag(win)(), 'ga4')
  assert.equal(win.dataLayer.length, 1)
})

test('Phase 3: a tag that fails to load is reported, so advertising stays off', () => {
  const env = fakeEnv()
  const cmp = createGoogleCmp(env)
  let changes = 0
  cmp.onChange(() => changes++)
  cmp.configure('pub-1234567890123456')
  assert.equal(cmp.failed, false)
  cmp.load()
  env.appended[0].onerror()
  assert.equal(cmp.failed, true)
  assert.ok(changes >= 2)
})
