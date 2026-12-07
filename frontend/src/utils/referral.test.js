import test from 'node:test'
import assert from 'node:assert/strict'
import { _setStorageForTests, configureConsentVersion, saveConsent } from './consent.js'
import {
  REFERRAL_STORAGE_KEY, _resetReferralForTests, captureFromSearch, captureReferral, clearReferral, currentReferral,
  handleConsentChange, normalizeReferralCode, setTypedReferral,
} from './referral.js'

function fakeStorage() {
  const data = {}
  return { data, getItem: (k) => (k in data ? data[k] : null), setItem: (k, v) => { data[k] = String(v) }, removeItem: (k) => { delete data[k] } }
}

function setup({ marketing }) {
  const store = fakeStorage()
  _setStorageForTests(store)
  configureConsentVersion('1')
  saveConsent({ preferences: false, analytics: false, marketing })
  _resetReferralForTests(store, () => new Date('2026-12-07T10:00:00Z'))
  return store
}

test('only safe public codes are accepted (no URLs, emails or scripts)', () => {
  assert.equal(normalizeReferralCode(' fict-12 '), 'FICT-12')
  for (const bad of ['', 'ab', 'a@b.com', 'https://evil.example', '<script>', 'x'.repeat(40), '-ABC', null, 5]) {
    assert.equal(normalizeReferralCode(bad), null, String(bad))
  }
  setup({ marketing: false })
  assert.equal(captureFromSearch('?ref=javascript:alert(1)'), null)
  assert.equal(currentReferral(), null)
})

test('without Marketing consent the link lives in page memory only', () => {
  const store = setup({ marketing: false })
  assert.equal(captureFromSearch('?utm=x&ref=fict-12'), 'FICT-12')
  assert.deepEqual(currentReferral(), { code: 'FICT-12', source: 'link', capturedAt: '2026-12-07T10:00:00.000Z' })
  assert.equal(store.data[REFERRAL_STORAGE_KEY], undefined)
})

test('with Marketing consent it persists; withdrawal deletes it', () => {
  const store = setup({ marketing: true })
  captureReferral('FICT-12')
  assert.equal(JSON.parse(store.data[REFERRAL_STORAGE_KEY]).code, 'FICT-12')
  saveConsent({ preferences: false, analytics: false, marketing: false })
  handleConsentChange()
  assert.equal(store.data[REFERRAL_STORAGE_KEY], undefined)
})

test('a stored referral is read back on a later visit only with consent', () => {
  const store = setup({ marketing: true })
  store.data[REFERRAL_STORAGE_KEY] = JSON.stringify({ code: 'FICT-77', capturedAt: '2026-12-01T00:00:00Z' })
  _resetReferralForTests(store, () => new Date('2026-12-07T10:00:00Z'))
  assert.equal(currentReferral().code, 'FICT-77')
  saveConsent({ preferences: false, analytics: false, marketing: false })
  _resetReferralForTests(store, () => new Date('2026-12-07T10:00:00Z'))
  assert.equal(currentReferral(), null)
})

test('the most recent link wins and a typed code wins over any link', () => {
  setup({ marketing: false })
  captureReferral('FICT-1')
  captureReferral('FICT-2')
  assert.equal(currentReferral().code, 'FICT-2')
  setTypedReferral('typed-9')
  assert.deepEqual(currentReferral(), { code: 'TYPED-9', source: 'checkout_code' })
  setTypedReferral(null) // the buyer removed it
  assert.equal(currentReferral(), null)
  captureReferral('FICT-3') // a new link after that is used again
  assert.equal(currentReferral().code, 'FICT-3')
  clearReferral()
  assert.equal(currentReferral(), null)
})

test('a very old stored referral is discarded', () => {
  const store = setup({ marketing: true })
  store.data[REFERRAL_STORAGE_KEY] = JSON.stringify({ code: 'FICT-OLD', capturedAt: '2025-01-01T00:00:00Z' })
  _resetReferralForTests(store, () => new Date('2026-12-07T10:00:00Z'))
  assert.equal(currentReferral(), null)
  assert.equal(store.data[REFERRAL_STORAGE_KEY], undefined)
})
