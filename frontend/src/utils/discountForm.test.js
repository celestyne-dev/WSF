import { test } from 'node:test'
import assert from 'node:assert/strict'
import { bpsToPercent, discountFormToPayload, discountToForm, EMPTY_DISCOUNT, percentToBps } from './discountForm.js'

test('percent <-> basis points without floats', () => {
  assert.equal(percentToBps('10'), 1000)
  assert.equal(percentToBps('12.5'), 1250)
  assert.equal(percentToBps('0.01'), 1)
  assert.equal(percentToBps('100'), null)
  assert.equal(percentToBps('0'), null)
  assert.equal(percentToBps('12.345'), null)
  assert.equal(bpsToPercent(1250), '12.5')
  assert.equal(bpsToPercent(1000), '10')
})

test('discount form validates and builds the payload', () => {
  const form = { ...EMPTY_DISCOUNT, code: 'fict10', label: 'Fictional', percent: '10', maxRedemptions: '5', minimum: { KES: '100', USD: '' } }
  const { errors, body } = discountFormToPayload(form)
  assert.deepEqual(errors, {})
  assert.equal(body.code, 'FICT10')
  assert.equal(body.percentBps, 1000)
  assert.equal(body.maxRedemptions, 5)
  assert.deepEqual(body.minPurchase, { KES: 10000 })
  const fixed = discountFormToPayload({ ...form, kind: 'fixed', fixed: { KES: '', USD: '' } })
  assert.ok(fixed.errors.fixed)
  assert.ok(discountFormToPayload({ ...form, maxPerCustomer: '1.5' }).errors.maxPerCustomer)
  assert.ok(discountFormToPayload({ ...form, scope: 'selected', targets: [] }).errors.targets)
  const back = discountToForm({ code: 'X10', label: 'L', status: 'enabled', kind: 'fixed', fixedAmounts: { USD: 250 }, scope: 'all', targets: [] })
  assert.equal(back.fixed.USD, '2.50')
})
