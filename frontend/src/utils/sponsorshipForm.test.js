import test from 'node:test'
import assert from 'node:assert/strict'
import { EMPTY_SPONSORSHIP, reportValue, sponsorshipFormToPayload, sponsorshipLine, sponsorshipToForm } from './sponsorshipForm.js'

const filled = { ...EMPTY_SPONSORSHIP, sponsorId: '3', targetId: '9', reference: ' FICT-1 ', disclosureText: 'Fictional.' }

test('a draft needs a sponsor, a target, a reference and wording that fits the arrangement', () => {
  assert.deepEqual(Object.keys(sponsorshipFormToPayload(EMPTY_SPONSORSHIP).errors).sort(), ['reference', 'sponsorId', 'targetId'])
  const bad = sponsorshipFormToPayload({ ...filled, acknowledgementLabel: 'Developed in partnership with' })
  assert.ok(bad.errors.acknowledgementLabel)
  const { errors, body } = sponsorshipFormToPayload(filled)
  assert.deepEqual(errors, {})
  assert.equal(body.reference, 'FICT-1')
  assert.deepEqual(body.target, { type: 'program', id: 9 })
  assert.equal('discountCodeId' in body, false) // only finance staff send a code
})

test('only subsidised access can carry a code, and only for finance staff', () => {
  const form = { ...filled, sponsorshipModel: 'subsidised_access', discountCodeId: '4' }
  assert.equal(sponsorshipFormToPayload(form, { canLinkCode: true }).body.discountCodeId, 4)
  assert.equal('discountCodeId' in sponsorshipFormToPayload({ ...form, sponsorshipModel: 'campaign' }, { canLinkCode: true }).body, false)
})

test('an active sponsorship only sends the end date and reporting permission', () => {
  const { body } = sponsorshipFormToPayload({ ...filled, endsOn: '2027-03-31', reportingPermitted: true }, { status: 'active' })
  assert.deepEqual(body, { endsOn: '2027-03-31', reportingPermitted: true })
})

test('round trip and withheld report values', () => {
  const form = sponsorshipToForm({ sponsor: { id: 3 }, target: { type: 'path', id: 2 }, reference: 'R', logoMediaId: 5, logoUrl: '/u/x.png' })
  assert.equal(form.targetType, 'path')
  assert.deepEqual(form.logo, { id: 5, mediaPath: '/u/x.png' })
  assert.equal(reportValue(null, 5), 'fewer than 5')
  assert.equal(reportValue(0, 5), '0')
})

test('the card line uses only the approved label and name', () => {
  assert.equal(sponsorshipLine({ label: 'Supported by', sponsorName: 'Fictional Foundation' }), 'Supported by Fictional Foundation')
  assert.equal(sponsorshipLine(null), '')
})
