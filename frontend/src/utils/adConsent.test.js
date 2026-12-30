import { test } from 'node:test'
import assert from 'node:assert/strict'
import { adSignals, combineUsPrivacy, createGoogleCmp, ensureGtag, fcUsStatus, GOOGLE_CMP_BASE, usPrivacyFromGpp } from './adConsent.js'
import { adConsentGate } from './adEligibility.js'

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
  const before = env.win.googlefc.callbackQueue.length // the US state callback
  cmp.showChoices()
  assert.equal(env.win.googlefc.callbackQueue.length, before + 1)
  env.win.googlefc.callbackQueue.at(-1)()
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

// --- Phase 5 follow-up: Google's initial US state answer and visitor regions ------------------
// A simulated googlefc object. The enum VALUES are deliberately arbitrary
// strings: WSF must match Google's runtime enum by key, never by a number.
const fcEnum = { UNKNOWN: 'u-0', DOES_NOT_APPLY: 'u-1', NOT_OPTED_OUT: 'u-2', OPTED_OUT: 'u-3' }
const fc = (key, values = fcEnum) => ({
  usstatesoptout: { InitialUsStatesOptOutStatusEnum: values, getInitialUsStatesOptOutStatus: () => values[key] },
})

test('fcUsStatus: maps Google\'s runtime enum by key; anything else is unknown', () => {
  assert.equal(fcUsStatus(fc('DOES_NOT_APPLY')), 'does_not_apply')
  assert.equal(fcUsStatus(fc('NOT_OPTED_OUT')), 'not_opted_out')
  assert.equal(fcUsStatus(fc('OPTED_OUT')), 'opted_out')
  assert.equal(fcUsStatus(fc('UNKNOWN')), 'unknown')
  for (const bad of [undefined, null, {}, { usstatesoptout: {} }, { usstatesoptout: { getInitialUsStatesOptOutStatus: () => 1 } }]) {
    assert.equal(fcUsStatus(bad), 'unknown')
  }
  // A value not in the enum, a renamed key, or a duplicated value: unknown.
  assert.equal(fcUsStatus({ usstatesoptout: { InitialUsStatesOptOutStatusEnum: fcEnum, getInitialUsStatesOptOutStatus: () => 2 } }), 'unknown')
  assert.equal(fcUsStatus(fc('X', { US_DOES_NOT_APPLY: 'a', X: 'a' })), 'unknown')
  assert.equal(fcUsStatus(fc('DOES_NOT_APPLY', { DOES_NOT_APPLY: 1, NOT_OPTED_OUT: 1 })), 'unknown')
  assert.equal(fcUsStatus({ usstatesoptout: { InitialUsStatesOptOutStatusEnum: fcEnum, getInitialUsStatesOptOutStatus: () => { throw new Error('x') } } }), 'unknown')
})

test('combineUsPrivacy: any opt-out wins; disagreement is unavailable', () => {
  for (const gpp of ['pending', 'unavailable', 'not_applicable', 'not_opted_out', 'opted_out']) {
    assert.equal(combineUsPrivacy(gpp, 'opted_out'), 'opted_out', gpp)
    for (const f of ['unknown', 'does_not_apply', 'not_opted_out']) assert.equal(combineUsPrivacy('opted_out', f), 'opted_out')
  }
  assert.equal(combineUsPrivacy('not_applicable', 'not_opted_out'), 'unavailable')
  assert.equal(combineUsPrivacy('not_opted_out', 'does_not_apply'), 'unavailable')
})

test('combineUsPrivacy: GPP decides; Google\'s "does not apply" only replaces an ABSENT GPP API', () => {
  assert.equal(combineUsPrivacy('not_applicable', 'unknown'), 'not_applicable')
  assert.equal(combineUsPrivacy('not_applicable', 'does_not_apply'), 'not_applicable')
  assert.equal(combineUsPrivacy('not_opted_out', 'not_opted_out'), 'not_opted_out')
  assert.equal(combineUsPrivacy('pending', 'does_not_apply'), 'pending')
  assert.equal(combineUsPrivacy('unavailable', 'does_not_apply', { gppAbsent: true }), 'not_applicable')
  // GPP present but failing / unreadable: never relaxed.
  assert.equal(combineUsPrivacy('unavailable', 'does_not_apply'), 'unavailable')
  // Google's "not opted out" never replaces GPP (a later opt-out could not be followed).
  assert.equal(combineUsPrivacy('unavailable', 'not_opted_out', { gppAbsent: true }), 'unavailable')
  assert.equal(combineUsPrivacy('unavailable', 'unknown', { gppAbsent: true }), 'unavailable')
  assert.equal(combineUsPrivacy('garbage', 'does_not_apply', { gppAbsent: true }), 'unavailable')
})

// Full path: simulated Google tag -> createGoogleCmp -> adConsentGate.
function visitor({ gdprApplies, gpp, fcKey, fcFires = true }) {
  const env = fakeEnv()
  const cmp = createGoogleCmp(env)
  cmp.configure(PUB)
  cmp.load()
  if (gdprApplies !== undefined) env.win.__tcfapi = (cmd, v, cb) => cb({ gdprApplies }, true)
  if (gpp) env.win.__gpp = (cmd, cb) => cb({ eventName: 'listenerRegistered', pingData: gpp }, true)
  env.win.googlefc.usstatesoptout = fc(fcKey).usstatesoptout
  env.runTimers()
  if (fcFires) {
    for (const entry of env.win.googlefc.callbackQueue) entry?.INITIAL_US_STATES_OPT_OUT_DATA_READY?.()
  }
  const gate = (marketing = true, gpc = false) =>
    adConsentGate({
      consent: { decided: true, marketing, gpc },
      cmp: { configured: true, failed: cmp.failed, gdprApplies: cmp.gdprApplies, usPrivacy: cmp.usPrivacy },
    })
  return { cmp, gate }
}
const NONE = ping({ applicableSections: [-1], parsedSections: {} })

test('European visitor: Google\'s TCF message decides; GPC still blocks', () => {
  const v = visitor({ gdprApplies: true, gpp: ping({ applicableSections: [2], parsedSections: {} }), fcKey: 'DOES_NOT_APPLY' })
  assert.deepEqual(v.gate(), { allowed: true, personalised: 'google' })
  assert.equal(v.gate(true, true).reason, 'gpc_opt_out')
})

test('US visitor: allowed only with a readable "not opted out" and Marketing; opt-out from either signal blocks', () => {
  assert.deepEqual(visitor({ gdprApplies: false, gpp: ping(), fcKey: 'NOT_OPTED_OUT' }).gate(), { allowed: true, personalised: true })
  assert.equal(visitor({ gdprApplies: false, gpp: ping(), fcKey: 'NOT_OPTED_OUT' }).gate(false).reason, 'marketing_declined')
  assert.equal(visitor({ gdprApplies: false, gpp: ping({ parsedSections: usnat({ SharingOptOut: 1 }) }), fcKey: 'NOT_OPTED_OUT' }).gate().reason, 'us_opt_out')
  assert.equal(visitor({ gdprApplies: false, gpp: ping(), fcKey: 'OPTED_OUT' }).gate().reason, 'us_opt_out')
  assert.equal(visitor({ gdprApplies: false, gpp: ping(), fcKey: 'NOT_OPTED_OUT' }).gate(true, true).reason, 'gpc_opt_out')
  // US state in force per Google, but GPP absent: cannot follow a later opt-out.
  assert.equal(visitor({ gdprApplies: false, fcKey: 'NOT_OPTED_OUT' }).gate().reason, 'us_privacy_unavailable')
})

test('international visitor (outside Europe and the US)', () => {
  // GPP present and says no section applies (IAB: applicableSections [-1]).
  assert.deepEqual(visitor({ gdprApplies: false, gpp: NONE, fcKey: 'DOES_NOT_APPLY' }).gate(), { allowed: true, personalised: true })
  assert.deepEqual(visitor({ gdprApplies: false, gpp: NONE, fcKey: 'UNKNOWN', fcFires: false }).gate(), { allowed: true, personalised: true })
  // GPP API never offered: Google's own "does not apply" is enough.
  assert.deepEqual(visitor({ gdprApplies: false, fcKey: 'DOES_NOT_APPLY' }).gate(), { allowed: true, personalised: true })
  // ...but not without it: no GPP and no Google answer stays blocked.
  assert.equal(visitor({ gdprApplies: false, fcKey: 'UNKNOWN' }).gate().reason, 'us_privacy_unavailable')
  assert.equal(visitor({ gdprApplies: false, fcKey: 'DOES_NOT_APPLY', fcFires: false }).gate().reason, 'us_privacy_unavailable')
  // Marketing refused or GPC: blocked as everywhere.
  assert.equal(visitor({ gdprApplies: false, gpp: NONE, fcKey: 'DOES_NOT_APPLY' }).gate(false).reason, 'marketing_declined')
  assert.equal(visitor({ gdprApplies: false, fcKey: 'DOES_NOT_APPLY' }).gate(true, true).reason, 'gpc_opt_out')
  // GPP present but broken: never relaxed by Google's answer.
  assert.equal(visitor({ gdprApplies: false, gpp: { cmpStatus: 'error' }, fcKey: 'DOES_NOT_APPLY' }).gate().reason, 'us_privacy_unavailable')
})

test('any visitor: TCF applicability unknown (no __tcfapi answer) stays blocked, whatever the US signals say', () => {
  assert.equal(visitor({ gpp: NONE, fcKey: 'DOES_NOT_APPLY' }).gate().reason, 'cmp_pending')
})

test('nothing uses language, time zone or similar to guess the jurisdiction', async () => {
  const { readFileSync } = await import('node:fs')
  for (const file of ['./adConsent.js', './adEligibility.js', './adStatus.js', './adsense.js']) {
    const src = readFileSync(new URL(file, import.meta.url), 'utf8')
    assert.doesNotMatch(src, /navigator\.language|timeZone|Intl\.DateTimeFormat|getTimezoneOffset|geoip|country/i, file)
  }
})

// --- Phase 5.1: where Google's consent tag may load, and WSF's banner vs Google's dialog --------

test('consentMessageDocument: never in Studio, the API or on secret-bearing pages', async () => {
  const { consentMessageDocument } = await import('./adConsent.js')
  for (const ok of ['/', '/fictional-story', '/administrators-story', '/apiary-notes', '/account', '/account/privacy', '/login', '/circle', '/checkout']) {
    assert.equal(consentMessageDocument(ok), true, ok)
  }
  for (const no of ['/admin', '/admin/settings', '/api', '/api/v1/ads/status', '/checkout/circle', '/purchases/access', '/recover-purchases',
    '/reset-password', '/verify-email', '/newsletter/confirm', '/newsletter/unsubscribe', '/account/deletion/cancel']) {
    assert.equal(consentMessageDocument(no), false, no)
  }
})

test('TCF cmpuishown marks Google\'s European dialog as on screen until the visitor acts', () => {
  const env = fakeEnv()
  const cmp = createGoogleCmp(env)
  cmp.configure(PUB)
  cmp.load()
  let listener
  env.win.__tcfapi = (cmd, v, cb) => { listener = cb }
  env.win.__gpp = () => {}
  env.runTimers()
  let notified = 0
  cmp.onChange(() => (notified += 1))
  assert.equal(cmp.messageVisible, false)
  listener({ gdprApplies: true, eventStatus: 'cmpuishown' }, true)
  assert.equal(cmp.messageVisible, true)
  assert.equal(cmp.gdprApplies, true)
  listener({ gdprApplies: true, eventStatus: 'useractioncomplete' }, true)
  assert.equal(cmp.messageVisible, false)
  listener({ gdprApplies: true, eventStatus: 'cmpuishown' }, true) // reopened (revocation link)
  listener({ gdprApplies: true, eventStatus: 'tcloaded' }, true)
  assert.equal(cmp.messageVisible, false)
  listener({ gdprApplies: true }, false) // unsuccessful: ignored
  assert.equal(notified, 4)
})

test('Phase 5.1 wiring: tag loads only where the first document allows it; one dialog at a time', async () => {
  const { readFileSync } = await import('node:fs')
  const manager = readFileSync(new URL('../components/consent/AdConsentManager.jsx', import.meta.url), 'utf8')
  assert.match(manager, /consentMessageDocument\(pathname\) && consentMessageDocument\(INITIAL_DOCUMENT_PATH\)/)
  assert.doesNotMatch(manager, /settings?.advertising|adsenseLoader|advertisingActive/) // independent of the advertising switch
  const banner = readFileSync(new URL('../components/consent/CookieConsent.jsx', import.meta.url), 'utf8')
  assert.match(banner, /!managerOpen && !googleDialog/)
  assert.match(banner, /function openGoogleChoices\(\) \{\s*onClose\(\)\s*setTimeout\(\(\) => googleCmp\?\.showChoices\(\), 0\)/)
})
