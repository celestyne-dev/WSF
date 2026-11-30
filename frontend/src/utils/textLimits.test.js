import { test } from 'node:test'
import assert from 'node:assert/strict'
import { TEXT_LIMITS, remainingLabel } from './textLimits.js'

test('limits match the server columns', () => {
  assert.deepEqual(TEXT_LIMITS, { altText: 255, caption: 500, credit: 2000, copyrightSource: 255 })
})

test('counter at the boundaries', () => {
  assert.equal(remainingLabel('', 2000), '0 / 2000 characters')
  assert.equal(remainingLabel('x'.repeat(1999), 2000), '1999 / 2000 characters')
  assert.match(remainingLabel('x'.repeat(2000), 2000), /Limit reached: 2000/)
})
