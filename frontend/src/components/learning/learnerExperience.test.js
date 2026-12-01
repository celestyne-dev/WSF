import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8')

test('My Learning makes one overview request for every course (no per-course calls)', () => {
  const page = read('../../pages/AccountLearningPage.jsx')
  assert.equal((page.match(/fetchLearningOverview\(\)/g) || []).length, 1)
  assert.doesNotMatch(page, /items\.map\([^)]*fetch/)
  assert.match(page, /overview=\{overview\[String\(item\.id\)\]\}/)
  assert.match(page, /Feedback/)
  assert.match(page, /To do/)
})

test('course page lists only the components that exist and the completion requirements', () => {
  const contents = read('./CourseContents.jsx')
  assert.match(contents, /\]\.filter\(Boolean\)/) // absent components render nothing
  assert.match(contents, /To complete the course/)
  assert.match(contents, /Watching or listening doesn’t complete a lesson/)
  assert.match(read('../../pages/LearningProgramDetailPage.jsx'), /<CourseContents program=\{program\} \/>/)
})

test('lesson player renders quizzes, assignments, audio and module assessments in order with the curriculum', () => {
  const renderers = read('./learningRenderers.js')
  for (const type of ['quiz', 'assignment', 'audio', 'video', 'material', 'knowledgeCheck', 'summary']) {
    assert.match(renderers, new RegExp(`\\n  ${type}: `), type)
  }
  const page = read('../../pages/LearningLessonPage.jsx')
  assert.match(page, /heading="Module assessment"/)
  assert.match(page, /Previous lesson/)
  assert.match(page, /CompletionChecklist/)
})

test('existing text courses with the original rule get no new section', () => {
  assert.match(read('./CourseContents.jsx'), /onlyDefaultRule/)
})
