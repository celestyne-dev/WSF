import { test } from 'node:test'
import assert from 'node:assert/strict'
import { attributionLabel, recordedConsent } from './storyRights.js'

test('rights recorded before Phase 5 read "Not recorded", never a guessed consent', () => {
  assert.equal(recordedConsent(null), 'Not recorded')
  assert.equal(recordedConsent(undefined), 'Not recorded')
  assert.equal(recordedConsent(true), 'Given')
  assert.equal(recordedConsent(false), 'Not given')
})

test('attribution labels, including anonymous and unrecorded', () => {
  assert.equal(attributionLabel('anonymous'), 'Anonymous')
  assert.equal(attributionLabel('first_name'), 'First name only')
  assert.equal(attributionLabel('full_name'), 'Full name')
  assert.equal(attributionLabel(null), 'Not recorded')
})
