import { test } from 'node:test'
import assert from 'node:assert/strict'
import { partnerCanEdit, partnerDetailsPayload, rateLabel } from './partnerCourseForm.js'

test('partner payload carries only partner-editable keys', () => {
  const body = partnerDetailsPayload({
    title: '  Fictional course ', learningOutcomes: ['  a ', '', 'b'], durationValue: '3', heroMedia: { id: 7 },
    accessType: 'free', productSlug: 'x', status: 'published', certificateEnabled: true, featured: true,
    providerOrganizationSlug: 'other', primaryInstructorSlug: 'someone',
  })
  assert.equal(body.title, 'Fictional course')
  assert.deepEqual(body.learningOutcomes, ['a', 'b'])
  assert.equal(body.durationValue, 3)
  assert.equal(body.heroMediaId, 7)
  for (const key of ['accessType', 'productSlug', 'status', 'certificateEnabled', 'featured', 'providerOrganizationSlug', 'primaryInstructorSlug']) {
    assert.equal(key in body, false, key)
  }
})

test('empty optional values are sent as null, not dropped', () => {
  const body = partnerDetailsPayload({ title: 'T', durationValue: '', heroMedia: null })
  assert.equal(body.durationValue, null)
  assert.equal(body.heroMediaId, null)
})

test('editing is allowed only in draft and changes requested', () => {
  assert.equal(partnerCanEdit('draft'), true)
  assert.equal(partnerCanEdit('changes_requested'), true)
  for (const s of ['submitted', 'approved', 'published', null]) assert.equal(partnerCanEdit(s), false)
})

test('a withheld small-cohort rate says why', () => {
  assert.equal(rateLabel(null, 5), 'Shown from 5 learners')
  assert.equal(rateLabel(40, 5), '40%')
})

test('D3c: final assessment and proposed completion rules are sent, apply-to never is', () => {
  const q = [{ id: 'q1', prompt: 'P', kind: 'single', options: [{ id: 'a', text: 'A', correct: true }] }]
  const body = partnerDetailsPayload({
    title: 'T', finalAssessmentQuestions: q, finalAssessmentRequired: true, finalAssessmentPassingScore: '80',
    finalAssessmentSettings: { maxAttempts: 2 }, completionRules: { requireAllLessons: true },
    completionRulesApplyTo: 'unfinished_learners', sequentialUnlock: 'lessons',
  })
  assert.deepEqual(body.finalAssessment, q)
  assert.equal(body.finalAssessmentRequired, true)
  assert.equal(body.finalAssessmentPassingScore, 80)
  assert.deepEqual(body.finalAssessmentSettings, { maxAttempts: 2 })
  assert.deepEqual(body.completionRules, { requireAllLessons: true })
  assert.equal(body.sequentialUnlock, 'lessons')
  assert.equal('completionRulesApplyTo' in body, false)
  const blank = partnerDetailsPayload({ title: 'T' })
  assert.deepEqual(blank.finalAssessment, [])
  assert.equal('completionRules' in blank, false)
})
