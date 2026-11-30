import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { assessmentStatusText, resumeLessonId } from './learning.js'

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8')
const base = { status: 'active', completedLessonIds: [1], nextLessonId: 2, completedAt: null }

test('continue learning resumes the last unfinished lesson, else the next one', () => {
  assert.equal(resumeLessonId({ ...base, lastLessonId: 3 }), 3)
  assert.equal(resumeLessonId({ ...base, lastLessonId: 1 }), 2) // last one already completed
  assert.equal(resumeLessonId({ ...base, lastLessonId: null }), 2)
  assert.equal(resumeLessonId({ ...base, status: 'withdrawn', lastLessonId: 3 }), null)
  assert.equal(resumeLessonId({ ...base, completedAt: '2026-01-01', lastLessonId: 3, nextLessonId: null }), null)
})

test('assessment status uses only the learner\'s own results', () => {
  assert.equal(assessmentStatusText({}), null)
  const a = { finalAssessment: { required: true, passingScore: 70 } }
  assert.equal(assessmentStatusText({ ...a, finalAssessmentPassed: true }), 'Final assessment: passed')
  assert.equal(assessmentStatusText({ ...a, finalAssessmentBestScore: 40 }), 'Final assessment: best score 40% (pass mark 70%)')
  assert.match(assessmentStatusText({ finalAssessment: { required: false, passingScore: 60 } }), /^Optional final assessment: not taken yet/)
})

test('opening a lesson records the resume point but never completes it', () => {
  const page = read('../pages/LearningLessonPage.jsx')
  assert.match(page, /recordLessonVisit\(visitEnrollmentId, visitLessonId\)/)
  assert.doesNotMatch(page, /useEffect\([^)]*markLessonComplete/)
  const dashboard = read('../pages/AccountLearningPage.jsx')
  assert.match(dashboard, /resumeLessonId\(item\)/)
  assert.match(dashboard, /More courses to explore/)
})
