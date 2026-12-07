import { test } from 'node:test'
import assert from 'node:assert/strict'
import { agreementBody, bpsToPercent, minorToInput, percentToBps, toMinor } from './commerceInput.js'

test('money input is parsed exactly into minor units, never rounded', () => {
  assert.equal(toMinor('1234.5', 'KES'), 123450)
  assert.equal(toMinor('1,000', 'KES'), 100000)
  assert.equal(toMinor('19.99', 'USD'), 1999)
  assert.equal(toMinor('0.1', 'USD'), 10)
  assert.equal(toMinor('1.005', 'USD'), null)
  assert.equal(toMinor('-5', 'KES'), null)
  assert.equal(toMinor('abc', 'KES'), null)
  assert.equal(toMinor('', 'KES'), null)
  assert.equal(toMinor('10', 'EUR'), null)
})

test('minor units render back to an editable decimal string', () => {
  assert.equal(minorToInput(123450, 'KES'), '1234.50')
  assert.equal(minorToInput(5, 'USD'), '0.05')
  assert.equal(minorToInput(-1999, 'USD'), '-19.99')
})

test('percentages map to basis points with at most two decimals', () => {
  assert.equal(percentToBps('62.5'), 6250)
  assert.equal(percentToBps('70'), 7000)
  assert.equal(percentToBps('100'), 10000)
  assert.equal(percentToBps('100.01'), null)
  assert.equal(percentToBps('33.333'), null)
  assert.equal(bpsToPercent(6250), '62.5')
  assert.equal(bpsToPercent(7000), '70')
  assert.equal(bpsToPercent(3333), '33.33')
})

test('agreement form becomes an API body without inventing any term', () => {
  const blank = {
    reference: 'FICTIONAL-001', partnerSharePercent: '', minimumPayout: { KES: '', USD: '' }, holdingDays: '',
    effectiveFrom: '', effectiveTo: '', refundResponsibility: '', chargebackResponsibility: '', affiliateCommissionBearer: '',
  }
  const { body } = agreementBody(blank)
  assert.equal(body.partnerShareBps, null)
  assert.equal(body.holdingDays, null)
  assert.deepEqual(body.minimumPayout, {})
  assert.equal(body.refundResponsibility, null)
  assert.equal('partnerSharePercent' in body, false)

  const filled = agreementBody({ ...blank, partnerSharePercent: '62.5', minimumPayout: { KES: '1,000', USD: '' }, holdingDays: '14' }).body
  assert.equal(filled.partnerShareBps, 6250)
  assert.deepEqual(filled.minimumPayout, { KES: '1000' })
  assert.equal(filled.holdingDays, 14)

  assert.match(agreementBody({ ...blank, partnerSharePercent: '101' }).error, /percentage/)
  assert.match(agreementBody({ ...blank, minimumPayout: { KES: '10.001', USD: '' } }).error, /KES/)
  assert.match(agreementBody({ ...blank, holdingDays: '2.5' }).error, /whole number/)

  // Settlement method is sent as chosen; a blank subaccount reference is null, never invented.
  const manual = agreementBody({ ...blank, settlementMethod: 'manual', paystackSubaccountCode: '  ' }).body
  assert.equal(manual.settlementMethod, 'manual')
  assert.equal(manual.paystackSubaccountCode, null)
  assert.equal(agreementBody({ ...blank, paystackSubaccountCode: ' ACCT_fictional1 ' }).body.paystackSubaccountCode, 'ACCT_fictional1')
})
