import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { blockLimitProblems, curriculumLimitProblems, describeLimitProblems, plainLength, questionProblems } from './contentLimits.js'

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8')
const q = (extra = {}) => ({ id: 'q', prompt: 'P', kind: 'single', options: [{ id: 'a', text: 'A', correct: true }, { id: 'b', text: 'B' }], ...extra })

test('pre-save check names the block and field for every limit (same wording as the server)', () => {
  const problems = blockLimitProblems([
    { type: 'paragraph', text: 'x'.repeat(10000) }, // no limit on running text
    { type: 'reflection', title: 'R', prompts: ['a', 'b', 'c', 'd', 'e', 'f'] },
    { type: 'checklist', title: 'C', items: ['i'.repeat(201)] },
    { type: 'knowledgeCheck', title: 'K', questions: Array.from({ length: 6 }, () => q()) },
    { type: 'quiz', title: 'Q', passingScore: 101, questions: [q({ options: Array.from({ length: 7 }, (_, i) => ({ id: `o${i}`, text: 'x' })) })] },
    { type: 'audio', title: 'A', transcript: 't'.repeat(50001) },
    { type: 'assignment', title: 'A', minWords: 900, maxWords: 800 },
  ])
  assert.deepEqual(problems, [
    'Block 2 (Reflection): 6 prompts; the limit is 5.',
    'Block 3 (Checklist), item 1: 201 characters; the limit is 200.',
    'Block 4 (Knowledge check): 6 questions; the limit is 5.',
    'Block 5 (Quiz), question 1: 7 answer options; the limit is 6.',
    'Block 5 (Quiz): the passing score must be a whole number from 1 to 100.',
    'Block 6 (Audio): the transcript is 50,001 characters; the limit is 50,000.',
    'Block 7 (Assignment): the minimum words (900) is more than the maximum (800).',
  ])
  assert.deepEqual(blockLimitProblems([{ type: 'reflection', title: 'R', prompts: ['a', '', '  ', 'b', 'c', 'd', 'e'] }]), []) // blank lines don't count
  assert.equal(plainLength('<strong>a</strong>&amp;b'), 3)
  assert.deepEqual(questionProblems([q({ kind: 'true_false', options: [] })], 25, 'Final'), [])
})

test('curriculum check covers every lesson and module assessment; message says nothing was cut off', () => {
  const problems = curriculumLimitProblems([
    { title: 'Intro', lessons: [{ title: 'L1', content: [{ type: 'checklist', items: Array(21).fill('x') }] }], assessment: { questions: Array.from({ length: 26 }, () => q()) } },
  ])
  assert.deepEqual(problems, ['Module 1 "Intro", lesson 1 "L1": Block 1 (Checklist): 21 items; the limit is 20.', 'Module 1 "Intro" assessment: 26 questions; the limit is 25.'])
  assert.match(describeLimitProblems(problems, 'Curriculum'), /and 1 more\) Nothing has been saved or cut off/)
})

test('no Studio learning field silently cuts text: maxLength and slice(0, max) are gone from the block editors', () => {
  for (const file of ['../components/cms/ArticleBlockEditor.jsx', '../components/cms/QuestionListEditor.jsx', '../components/cms/AssessmentSettingsFields.jsx']) {
    const src = read(file)
    assert.doesNotMatch(src, /maxLength=\{\d/, file) // a counted LineListField limit is fine; a browser cut-off is not
    assert.doesNotMatch(src, /split\('\\n'\)\.slice\(0, max\)/, file)
  }
  assert.match(read('../pages/admin/AdminLearningProgramEditor.jsx'), /curriculumLimitProblems\(modules\)/)
  assert.match(read('../pages/admin/AdminPageEditor.jsx'), /blockLimitProblems\(submitted\.content\)/)
  assert.match(read('../pages/admin/AdminArticleEditor.jsx'), /blockLimitProblems\(form\.content\)/)
})

test('a paste that would not fit a maxLength field is refused, not cut', async () => {
  const { pasteOverflow } = await import('../hooks/useNoSilentPasteTruncation.js')
  const field = { maxLength: 10, value: 'abcdef', selectionStart: 6, selectionEnd: 6 }
  assert.deepEqual(pasteOverflow(field, '12345'), { max: 10, result: 11 })
  assert.equal(pasteOverflow(field, '1234'), null)
  assert.equal(pasteOverflow({ ...field, selectionStart: 0, selectionEnd: 6 }, '1234567890'), null) // replaces the selection
  assert.equal(pasteOverflow({ maxLength: -1, value: '' }, 'x'.repeat(999)), null)
  assert.match(read('../layouts/AdminLayout.jsx'), /useNoSilentPasteTruncation\(\)/)
  for (const file of ['../components/cms/HomepageModuleFields.jsx', '../components/cms/EngagementSettingsPanels.jsx']) {
    assert.doesNotMatch(read(file), /split\('\\n'\)\.slice\(0, \d\)/, file)
  }
})
