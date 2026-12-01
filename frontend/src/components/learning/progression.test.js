import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { programFormToPayload } from '../../utils/learningProgramPayload.js'

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8')

test('completion rules and lesson order: sent when the form has them, applied to current learners only by explicit choice', () => {
  const payload = programFormToPayload({ title: 'C', completionRules: { requireAllLessons: true, requireAssignmentsPassed: true }, completionRulesApplyTo: 'unfinished_learners', sequentialUnlock: 'lessons' })
  assert.deepEqual(payload.completionRules, { requireAllLessons: true, requireAssignmentsPassed: true })
  assert.equal(payload.completionRulesApplyTo, 'unfinished_learners')
  assert.equal(payload.sequentialUnlock, 'lessons')
  const untouched = programFormToPayload({ title: 'C' })
  assert.equal('completionRules' in untouched, false)
  assert.equal('completionRulesApplyTo' in untouched, false)
  const page = read('../../pages/admin/AdminLearningProgramEditor.jsx')
  assert.match(page, /Keep them on the rules they started with \(recommended\)/)
  assert.match(page, /certificates are never taken back/)
  assert.match(page, /<option value="off">Open: learners can take lessons in any order<\/option>/) // off by default
})

test('assignments: explicit submission with confirmation, private, reviewed by people', () => {
  const block = read('./AssignmentBlock.jsx')
  assert.match(block, /saveAssignmentDraft\(/)
  assert.match(block, /submitAssignment\(/)
  assert.match(block, /role="alertdialog"/)
  assert.match(block, /Only you and the course team can see your answer/)
  assert.match(block, /Private reflections elsewhere in the course stay on your device/)
  const reflection = read('./LearningBlocks.jsx')
  assert.match(reflection, /Your answers stay private on this device\./) // reflections are unchanged
  const studio = read('../../pages/admin/AdminLearningSubmissions.jsx')
  assert.match(studio, /reviewSubmission\(item\.id, decision, feedback\)/)
  assert.match(studio, /no automated or AI grading/)
  assert.match(read('../../routes/AppRoutes.jsx'), /learning\/:id\/submissions/)
})

test('locked lessons and requirements come from the server and are explained', () => {
  const hook = read('../../hooks/useCourse.js')
  assert.match(hook, /canReadLessons && !lesson\?\.locked/)
  const page = read('../../pages/LearningLessonPage.jsx')
  assert.match(page, /This lesson opens once you’ve finished the earlier ones\./)
  const checklist = read('./CompletionChecklist.jsx')
  assert.match(checklist, /enrollment\?\.completionRequirements/)
  assert.match(checklist, /Still to do: /)
})
