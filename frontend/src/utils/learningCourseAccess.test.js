import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { programFormToPayload } from './learningProgramPayload.js'
import { programAccessLabel } from './learningAccess.js'
import { sanitizeReturnTo } from './permissions.js'

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8')

test('free courses send their registration setting; new ones default to required', () => {
  assert.equal(programFormToPayload({ title: 'A', accessType: 'free' }).registrationRequired, true)
  assert.equal(programFormToPayload({ title: 'A', accessType: 'free', registrationRequired: false }).registrationRequired, false)
  assert.equal(programFormToPayload({ title: 'A', accessType: 'product', registrationRequired: true }).registrationRequired, false)
  assert.match(read('../pages/admin/AdminLearningProgramEditor.jsx'), /registrationRequired: true,/)
})

test('access label distinguishes public and account-required free courses', () => {
  assert.equal(programAccessLabel({ accessType: 'free' }), 'Free')
  assert.equal(programAccessLabel({ accessType: 'free', registrationRequired: true }), 'Free · account required')
})

test('lesson access follows the server answer, not the access type', () => {
  const hook = read('../hooks/useCourse.js')
  assert.match(hook, /program\.lessonsPublic \|\| protectedModules !== null/)
  assert.doesNotMatch(hook, /accessType === 'free' \|\| protectedModules/)
  assert.match(hook, /lesson\?\.isPreview && lesson\.contentAvailable !== false/)
  const curriculum = read('../components/learning/CourseCurriculum.jsx')
  assert.match(curriculum, /readable\(lesson\)/)
  assert.match(curriculum, /Free preview/)
})

test('enroll return URLs stay on site', () => {
  assert.equal(sanitizeReturnTo('/learning/course?enroll=1'), '/learning/course?enroll=1')
  assert.equal(sanitizeReturnTo('//evil.example/x'), null)
  assert.equal(sanitizeReturnTo('https://evil.example'), null)
  assert.equal(sanitizeReturnTo('/\\evil.example'), null)
})
