import test from 'node:test'
import assert from 'node:assert/strict'
import { cell, checkLabel, isoDay, monthStart, PAYOUT_ROWS, REPORT_ROWS } from './commerceReport.js'

test('report rows keep amounts owed to others separate from WSF figures', () => {
  const owed = REPORT_ROWS.filter((r) => r[2] === 'owed').map((r) => r[0])
  assert.deepEqual(owed, ['partnerEarningsMinor', 'affiliateCommissionsMinor'])
  const completed = PAYOUT_ROWS.find((r) => r[0] === 'payoutsCompletedMinor')
  const pending = PAYOUT_ROWS.find((r) => r[0] === 'payoutsInProgressMinor')
  assert.match(pending[1], /not yet paid/)
  assert.doesNotMatch(completed[1], /proposed/)
})

test('cells use the server-formatted amount and never compute one', () => {
  assert.equal(cell({ grossMinor: 150000, grossFormatted: 'KES 1,500.00' }, 'grossMinor'), 'KES 1,500.00')
  assert.equal(cell({ grossMinor: 150000 }, 'grossMinor'), '—')
  assert.equal(cell(null, 'grossMinor'), '—')
})

test('date helpers and labels', () => {
  assert.equal(monthStart(new Date(2026, 11, 7)), '2026-12-01')
  assert.equal(isoDay(new Date(2026, 0, 5)), '2026-01-05')
  assert.equal(checkLabel('duplicate_payout'), 'Payout reference used twice')
  assert.equal(checkLabel('something_new'), 'something_new')
})
