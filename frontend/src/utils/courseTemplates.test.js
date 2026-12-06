import test from 'node:test'
import assert from 'node:assert/strict'
import { COURSE_TEMPLATES, templateDocument } from './courseTemplates.js'

test('every template is an empty wsf-program structure for an existing program type', () => {
  const types = ['course', 'masterclass', 'program', 'learning_series', 'challenge']
  assert.equal(COURSE_TEMPLATES.length, 5)
  for (const t of COURSE_TEMPLATES) {
    const doc = templateDocument(t.key)
    assert.equal(doc.format, 'wsf-program')
    assert.equal(doc.version, 1)
    assert.ok(types.includes(doc.program.programType))
    assert.ok(doc.modules.length >= 1)
    for (const m of doc.modules) {
      assert.match(m.title, /^\[.*\]$/)
      assert.equal(m.assessment, undefined) // no empty assessments
      for (const l of m.lessons) {
        assert.match(l.title, /^\[.*\]$/) // clearly a title to replace
        assert.deepEqual(l.content, []) // no generated content
        assert.ok(['text', 'activity'].includes(l.lessonType))
      }
    }
  }
  assert.equal(templateDocument('nope'), null)
})
