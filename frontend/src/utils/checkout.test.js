import { test } from 'node:test'
import assert from 'node:assert/strict'
import { checkoutStatePresentation, fieldErrorsFrom, nextPollDelay, validateGuestCheckout } from './checkout.js'

test('guest checkout asks only for what it needs, with field-level messages', () => {
  const ok = { email: 'a@example.com', name: '', termsAccepted: true, ageConfirmed: true, newsletterOptIn: false }
  assert.deepEqual(validateGuestCheckout(ok, 16), {})
  const bad = validateGuestCheckout({ email: 'nope', termsAccepted: false, ageConfirmed: false }, 18)
  assert.deepEqual(Object.keys(bad).sort(), ['ageConfirmed', 'email', 'termsAccepted'])
  assert.match(bad.ageConfirmed, /18/)
  assert.equal(validateGuestCheckout({ ...ok, newsletterOptIn: false }, 16).newsletterOptIn, undefined)
})

test('backend field errors map to one message per field', () => {
  assert.deepEqual(fieldErrorsFrom({ email: ['Please enter a valid email address.'] }), { email: 'Please enter a valid email address.' })
  assert.deepEqual(fieldErrorsFrom(undefined), {})
})

test('success is only shown for a server-confirmed paid state', () => {
  for (const state of ['pending', 'processing', 'review', 'failed', 'cancelled', undefined]) {
    assert.notEqual(checkoutStatePresentation(state).title, 'Thank you for your purchase!')
  }
  assert.equal(checkoutStatePresentation('paid').tone, 'success')
  assert.equal(checkoutStatePresentation('pending').final, false)
  assert.equal(checkoutStatePresentation('failed').final, true)
})

test('pending payments are polled with backoff and then stop', () => {
  assert.equal(nextPollDelay(0), 2000)
  assert.equal(nextPollDelay(10), 5000)
  assert.equal(nextPollDelay(40), null)
})
