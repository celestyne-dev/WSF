import test from 'node:test'
import assert from 'node:assert/strict'
import { EMPTY_AGREEMENT, agreementFormToPayload, agreementToForm } from './affiliateForm.js'

test('blank terms stay blank: nothing is defaulted', () => {
  const { body } = agreementFormToPayload({ ...EMPTY_AGREEMENT })
  assert.equal(body.commissionBps, null)
  assert.equal(body.attributionDays, null)
  assert.equal(body.holdingDays, null)
  assert.equal(body.minimumPayout, null)
  assert.deepEqual(body.currencies, [])
})

test('rates and money are parsed exactly from strings', () => {
  const { body } = agreementFormToPayload({ ...EMPTY_AGREEMENT, commissionPercent: '12.5', currencies: ['USD', 'KES'],
    attributionDays: '30', holdingDays: '0', minimumKES: '1,000.50' })
  assert.equal(body.commissionBps, 1250)
  assert.deepEqual(body.currencies, ['KES', 'USD'])
  assert.equal(body.holdingDays, 0)
  assert.deepEqual(body.minimumPayout, { KES: 100050 })
  const fixed = agreementFormToPayload({ ...EMPTY_AGREEMENT, commissionKind: 'fixed', fixedUSD: '2.10' }).body
  assert.deepEqual(fixed.commissionFixed, { USD: 210 })
  assert.equal(fixed.commissionBps, null)
})

test('invalid input is reported, never rounded', () => {
  for (const over of [{ commissionPercent: '12.555' }, { commissionPercent: '101' }, { commissionPercent: '0' },
    { attributionDays: '1.5' }, { minimumKES: '-5' }, { minimumUSD: '1.001' }]) {
    assert.ok(agreementFormToPayload({ ...EMPTY_AGREEMENT, ...over }).errors, JSON.stringify(over))
  }
})

test('round trip from the API shape', () => {
  const form = agreementToForm({ commissionKind: 'percentage', commissionBps: 1333, currencies: ['KES'], scope: 'all',
    attributionDays: 14, holdingDays: 7, minimumPayout: { KES: 500000 }, effectiveFrom: '2026-01-01' })
  assert.equal(form.commissionPercent, '13.33')
  assert.equal(form.minimumKES, '5000.00')
  assert.equal(agreementFormToPayload(form).body.commissionBps, 1333)
})
