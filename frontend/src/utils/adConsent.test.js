import { test } from 'node:test'
import assert from 'node:assert/strict'
import { adSignals, createGoogleCmp, ensureGtag, GOOGLE_CMP_BASE, usPrivacyFromGpp } from './adConsent.js'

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
  assert.deepEqual(adSignals({ marketing: true, gpc: false, gdprApplies: false, usPrivacy: 'not_applicable' }), granted)
  assert.deepEqual(adSignals({ marketing: true, gpc: false, gdprApplies: false, usPrivacy: 'not_opted_out' }), granted)
  assert.deepEqual(adSignals({ marketing: false, gpc: false, gdprApplies: false, usPrivacy: 'not_applicable' }), denied)
  assert.deepEqual(adSignals({ marketing: true, gpc: true, gdprApplies: false, usPrivacy: 'not_applicable' }), denied)
})

test('Phase 5 signals: gdprApplies false is not permission; US opt-out and unknown US state deny', () => {
  const denied = { ad_storage: 'denied', ad_user_data: 'denied', ad_personalization: 'denied' }
  for (const usPrivacy of ['opted_out', 'pending', 'unavailable', undefined, 'bogus']) {
    assert.deepEqual(adSignals({ marketing: true, gpc: false, gdprApplies: false, usPrivacy }), denied, String(usPrivacy))
  }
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
  env.win.__gpp = () => {} // GPP present but silent: this test is about TCF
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

// --- Phase 5: IAB Global Privacy Platform (US state privacy) ----------------------------------
// Simulated PingReturn objects shaped per the IAB GPP CMP API 1.1; no real
// Google tag, no network.

const ping = (over = {}) => ({
  gppVersion: '1.1',
  cmpStatus: 'loaded',
  signalStatus: 'ready',
  supportedAPIs: ['2:tcfeuv2', '7:usnat', '8:usca', '11:usfl'],
  applicableSections: [7],
  parsedSections: { usnat: [{ Version: 1, SaleOptOut: 2, SharingOptOut: 2, TargetedAdvertisingOptOut: 2 }, { SubsectionType: 1, Gpc: false }] },
  ...over,
})
const usnat = (fields) => ({ usnat: [{ Version: 1, SaleOptOut: 2, SharingOptOut: 2, TargetedAdvertisingOptOut: 2, ...fields }] })

test('GPP: US National section in force, no opt-out', () => {
  assert.equal(usPrivacyFromGpp(ping()), 'not_opted_out')
})

test('GPP: each of sale, sharing and targeted-advertising opt-out counts, and GPC', () => {
  assert.equal(usPrivacyFromGpp(ping({ parsedSections: usnat({ SaleOptOut: 1 }) })), 'opted_out')
  assert.equal(usPrivacyFromGpp(ping({ parsedSections: usnat({ SharingOptOut: 1 }) })), 'opted_out')
  assert.equal(usPrivacyFromGpp(ping({ parsedSections: usnat({ TargetedAdvertisingOptOut: 1 }) })), 'opted_out')
  assert.equal(usPrivacyFromGpp(ping({ parsedSections: { usnat: [{ SaleOptOut: 2, SharingOptOut: 2, TargetedAdvertisingOptOut: 2 }, { SubsectionType: 1, Gpc: true }] } })), 'opted_out')
  // US National v3 (MSPA, Nov 2026) single opt-out field.
  assert.equal(usPrivacyFromGpp(ping({ parsedSections: { usnat: [{ Version: 3, MspaOptOut: 1 }] } })), 'opted_out')
  assert.equal(usPrivacyFromGpp(ping({ parsedSections: { usnat: [{ Version: 3, MspaOptOut: 2 }] } })), 'not_opted_out')
  // 0 = not applicable is not an opt-out.
  assert.equal(usPrivacyFromGpp(ping({ parsedSections: usnat({ SharingOptOut: 0 }) })), 'not_opted_out')
})

test('GPP: Florida and state sections use the same fields', () => {
  assert.equal(usPrivacyFromGpp(ping({ applicableSections: [11], parsedSections: { usfl: [{ SaleOptOut: 2, TargetedAdvertisingOptOut: 1 }] } })), 'opted_out')
  assert.equal(usPrivacyFromGpp(ping({ applicableSections: [8], parsedSections: { usca: [{ SaleOptOut: 2, SharingOptOut: 2 }] } })), 'not_opted_out')
})

test('GPP: no US section in force (or only TCF)', () => {
  assert.equal(usPrivacyFromGpp(ping({ applicableSections: [-1], parsedSections: {} })), 'not_applicable')
  assert.equal(usPrivacyFromGpp(ping({ applicableSections: [2], parsedSections: {} })), 'not_applicable')
})

test('GPP: pending, failed, missing or malformed data is never "allowed"', () => {
  assert.equal(usPrivacyFromGpp(ping({ signalStatus: 'not ready' })), 'pending')
  for (const bad of [
    null, undefined, 'x', {},
    ping({ cmpStatus: 'error' }),
    ping({ signalStatus: undefined }), // GPP 1.0 shape: no signal status
    ping({ applicableSections: [] }),
    ping({ applicableSections: [0] }), // stub placeholder
    ping({ applicableSections: [99] }), // section the CMP does not declare
    ping({ applicableSections: 'usnat' }),
    ping({ parsedSections: {} }), // US section in force but not represented
    ping({ parsedSections: { usnat: [{ Version: 1 }] } }), // no opt-out fields at all
    ping({ parsedSections: usnat({ SaleOptOut: 3 }) }), // value outside the spec
    ping({ parsedSections: usnat({ SaleOptOut: '1' }) }),
    ping({ supportedAPIs: undefined }),
  ]) {
    assert.equal(usPrivacyFromGpp(bad), 'unavailable', JSON.stringify(bad))
  }
  const hostile = ping()
  Object.defineProperty(hostile, 'parsedSections', { get() { throw new Error('boom') } })
  assert.equal(usPrivacyFromGpp(hostile), 'unavailable')
})

test('GPP: the deprecated US Privacy string is never relied on', () => {
  const legacy = ping({ supportedAPIs: ['6:uspv1'], applicableSections: [6], parsedSections: { uspv1: [{ OptOutSale: 'N' }] } })
  assert.equal(usPrivacyFromGpp(legacy), 'not_applicable') // => adConsentGate still needs Marketing; no US answer invented
  const both = ping({ supportedAPIs: ['6:uspv1', '7:usnat'], applicableSections: [6, 7], parsedSections: usnat({ SaleOptOut: 1 }) })
  assert.equal(usPrivacyFromGpp(both), 'opted_out')
})

function loadedCmp() {
  const env = fakeEnv()
  const cmp = createGoogleCmp(env)
  cmp.configure(PUB)
  cmp.load()
  env.win.__tcfapi = () => {}
  return { env, cmp }
}

test('GPP watch: reads Google\'s answer and follows later changes (opt-out via Google\'s link)', () => {
  const { env, cmp } = loadedCmp()
  let listener
  env.win.__gpp = (cmd, cb) => {
    assert.equal(cmd, 'addEventListener')
    listener = cb
  }
  assert.equal(cmp.usPrivacy, 'pending')
  env.runTimers()
  let notified = 0
  cmp.onChange(() => (notified += 1))
  listener({ eventName: 'listenerRegistered', pingData: ping({ signalStatus: 'not ready' }) }, true)
  assert.equal(cmp.usPrivacy, 'pending')
  listener({ eventName: 'signalStatus', data: 'ready', pingData: ping() }, true)
  assert.equal(cmp.usPrivacy, 'not_opted_out')
  assert.equal(cmp.usStateApplies, true)
  listener({ eventName: 'signalStatus', data: 'not ready', pingData: ping({ signalStatus: 'not ready' }) }, true)
  assert.equal(cmp.usPrivacy, 'pending')
  listener({ eventName: 'signalStatus', data: 'ready', pingData: ping({ parsedSections: usnat({ SaleOptOut: 1 }) }) }, true)
  assert.equal(cmp.usPrivacy, 'opted_out')
  assert.equal(notified, 3)
  listener({ eventName: 'x' }, false)
  assert.equal(cmp.usPrivacy, 'unavailable')
})

test('GPP watch: no API after the wait, or a throwing API, means unavailable', () => {
  const { env, cmp } = loadedCmp()
  env.runTimers()
  assert.equal(cmp.usPrivacy, 'unavailable')
  const second = loadedCmp()
  second.env.win.__gpp = () => {
    throw new Error('broken')
  }
  second.env.runTimers()
  assert.equal(second.cmp.usPrivacy, 'unavailable')
})

test('GPP watch: never writes to the GPP API (read-only listener)', () => {
  const { env } = loadedCmp()
  const calls = []
  env.win.__gpp = (cmd) => calls.push(cmd)
  env.runTimers()
  assert.deepEqual(calls, ['addEventListener'])
})
