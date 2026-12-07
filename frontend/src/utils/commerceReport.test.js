import test from 'node:test'
import assert from 'node:assert/strict'
import { cell, checkLabel, isoDay, monthStart, REPORT_ROWS, SETTLEMENT_ROWS } from './commerceReport.js'

test('report rows keep amounts owed to others separate from WSF figures', () => {
  const owed = REPORT_ROWS.filter((r) => r[2] === 'owed').map((r) => r[0])
  assert.deepEqual(owed, ['partnerEarningsMinor', 'affiliateCommissionsMinor'])
  const settlementOwed = SETTLEMENT_ROWS.filter((r) => r[2] === 'owed').map((r) => r[0])
  assert.deepEqual(settlementOwed, ['partnersOwedMinor', 'affiliatesOwedMinor'])
  assert.ok(SETTLEMENT_ROWS.some((r) => r[0] === 'recoveryDueMinor'))
  assert.ok(!SETTLEMENT_ROWS.some((r) => /payout|ledger/i.test(r[0])))
})

test('cells use the server-formatted amount and never compute one', () => {
  assert.equal(cell({ grossMinor: 150000, grossFormatted: 'KES 1,500.00' }, 'grossMinor'), 'KES 1,500.00')
  assert.equal(cell({ grossMinor: 150000 }, 'grossMinor'), '—')
  assert.equal(cell(null, 'grossMinor'), '—')
})

test('date helpers and labels', () => {
  assert.equal(monthStart(new Date(2026, 11, 7)), '2026-12-01')
  assert.equal(isoDay(new Date(2026, 0, 5)), '2026-01-05')
  assert.equal(checkLabel('duplicate_settlement'), 'Paid by Paystack split and also settled manually')
  assert.equal(checkLabel('recovery_due'), 'Refunded after the party was paid (recovery due)')
  assert.equal(checkLabel('something_new'), 'something_new')
})
