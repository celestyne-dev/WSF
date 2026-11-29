import { test } from 'node:test'
import assert from 'node:assert/strict'
import { describeValidationDetails } from './validationMessages.js'

test('names the Studio section instead of "Validation failed."', () => {
  const text = describeValidationDetails({ relatedPersonSlugs: { 0: ['Each entry must be a slug (text), not an object or number.'] } })
  assert.equal(text, 'Relationships → People: Each entry must be a slug (text), not an object or number.')
})

test('several fields, unknown fields and empty input', () => {
  const text = describeValidationDetails({ slug: ['Bad slug.'], commentsCloseAfterDays: ['Too big.'], extra: ['X'], more: ['Y'] })
  assert.match(text, /^URL slug: Bad slug\. · Comments → close after: Too big\. · extra: X · and 1 more$/)
  assert.equal(describeValidationDetails(null), null)
  assert.equal(describeValidationDetails({}), null)
})
