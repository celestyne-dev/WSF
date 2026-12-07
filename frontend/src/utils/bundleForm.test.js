import { test } from 'node:test'
import assert from 'node:assert/strict'
import { amountStringToMinor, bundleFormToPayload, bundleToForm } from './bundleForm.js'

test('amounts become integer minor units without floats', () => {
  assert.equal(amountStringToMinor('6000'), 600000)
  assert.equal(amountStringToMinor('19.9'), 1990)
  assert.equal(amountStringToMinor('0.07'), 7)
  assert.equal(amountStringToMinor('1.234'), null)
  assert.equal(amountStringToMinor('0'), null)
})

test('bundle form round trip and validation', () => {
  const form = bundleToForm({ programs: [{ id: 1, title: 'A' }, { id: 2, title: 'B' }], prices: { KES: 600000 }, checkoutMode: 'account', updatedAt: 'T' })
  assert.equal(form.prices.KES, '6000.00')
  const { errors, body } = bundleFormToPayload(form)
  assert.deepEqual(errors, {})
  assert.deepEqual(body.programIds, [1, 2])
  assert.deepEqual(body.prices, { KES: 600000 })
  assert.equal(body.expectedUpdatedAt, 'T')
  assert.ok(bundleFormToPayload({ ...form, programs: [{ id: 1 }, { id: 1 }] }).errors.programs)
  assert.ok(bundleFormToPayload({ ...form, programs: [{ id: 1 }] }).errors.programs)
  assert.ok(bundleFormToPayload({ ...form, prices: { KES: '', USD: '' } }).errors.prices)
})
