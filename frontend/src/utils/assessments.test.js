import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { DEFAULT_ASSESSMENT_SETTINGS, describeRules } from './assessments.js'
import { programFormToPayload } from './learningProgramPayload.js'

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8')

test('approved defaults: 70% pass mark, unlimited attempts, best score, no time limit', () => {
  assert.equal(DEFAULT_ASSESSMENT_SETTINGS.passingScore, 70)
  assert.equal(DEFAULT_ASSESSMENT_SETTINGS.maxAttempts, null)
  assert.equal(DEFAULT_ASSESSMENT_SETTINGS.scorePolicy, 'best')
  assert.equal(DEFAULT_ASSESSMENT_SETTINGS.timeLimitMinutes, null)
  assert.deepEqual(describeRules({ questionCount: 1, passingScore: 70, maxAttempts: null, scorePolicy: 'best' }),
    ['1 question', 'pass mark 70%', 'unlimited attempts', 'your best score counts'])
  assert.deepEqual(describeRules({ questionCount: 3, passingScore: 80, maxAttempts: 2, scorePolicy: 'latest', timeLimitMinutes: 15 }),
    ['3 questions', 'pass mark 80%', '2 attempts', 'your latest attempt counts', '15-minute time limit'])
})

test('final assessment settings are sent only when the form has them (never reset by an older form)', () => {
  assert.equal('finalAssessmentSettings' in programFormToPayload({ title: 'C' }), false)
  assert.deepEqual(programFormToPayload({ title: 'C', finalAssessmentSettings: { maxAttempts: 3 } }).finalAssessmentSettings, { maxAttempts: 3 })
  assert.equal(programFormToPayload({ title: 'C', finalAssessmentSettings: null }).finalAssessmentSettings, null)
})

test('curriculum saves always carry the module assessment as loaded (null removes it)', () => {
  const api = read('../api/learning.js')
  assert.match(api, /'assessment' in m \? \{ assessment: m\.assessment \|\| null \}/)
  // The API -> form mapping moved to utils/learningProgramForm.js (Batch D3b, shared with the partner editor).
  assert.match(read('./learningProgramForm.js'), /assessment: m\.assessment \|\| null,/)
  const page = read('../pages/admin/AdminLearningProgramEditor.jsx')
  assert.match(page, /title="Remove this module assessment\?"/) // destructive action is confirmed
})

test('the learner runner never grades or reveals answers itself', () => {
  const runner = read('../components/learning/AssessmentRunner.jsx')
  assert.match(runner, /submitAssessment\(enrollmentId, session\.sessionId, answers\)/)
  assert.doesNotMatch(runner, /\bo\.correct\b/) // options carry no answer flags; only the server's result says what was right
  assert.match(runner, /role="alertdialog"/) // submission confirmation
  assert.match(runner, /aria-label="Questions"/) // question navigation
  assert.match(runner, /role="timer"/)
  assert.match(runner, /Previous attempts/)
})
