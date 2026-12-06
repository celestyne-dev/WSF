import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { ensureKeys, filterLessons, formatMinutes, initiallyExpanded, lessonIssues, lessonKey, lessonNumber, lessonStats, moduleKey, moduleSummary, moveItem, programSummary } from './curriculumOutline.js'

// A course shaped like the guideline sizes: 24, 40 and 72 lessons.
function course(lessonCount, perModule = 8) {
  const modules = []
  let id = 1
  for (let m = 0; m * perModule < lessonCount; m += 1) {
    const lessons = []
    for (let l = 0; l < perModule && m * perModule + l < lessonCount; l += 1) {
      const n = m * perModule + l
      lessons.push({
        id: id++, title: `Lesson ${n + 1}`, lessonType: n % 5 === 0 ? 'video' : 'text', externalUrl: n % 5 === 0 ? 'https://vimeo.com/1' : '',
        durationMinutes: n % 7 === 0 ? '' : 12,
        content: [{ type: 'paragraph', text: 'x' }, ...(n % 4 === 0 ? [{ type: 'quiz', id: `q${n}`, questions: [] }] : []), ...(n % 9 === 0 ? [{ type: 'material', materialId: null }] : [])],
        isPreview: n === 0,
      })
    }
    modules.push({ id: 100 + m, title: `Module ${m + 1}`, lessons, assessment: m % 2 ? { questions: [{}, {}] } : null })
  }
  return modules
}

test('24, 40 and 72 lessons: totals, numbering, durations and stable keys', () => {
  for (const size of [24, 40, 72]) {
    const mods = course(size)
    const t = programSummary(mods)
    assert.equal(t.lessons, size)
    assert.equal(t.modules, Math.ceil(size / 8))
    const withoutDuration = mods.flatMap((m) => m.lessons).filter((l) => l.durationMinutes === '').length
    assert.equal(t.missingDuration, withoutDuration)
    assert.equal(t.minutes, (size - withoutDuration) * 12)
    const keys = mods.flatMap((m) => m.lessons.map(lessonKey))
    assert.equal(new Set(keys).size, size, 'unique keys')
    assert.equal(lessonNumber(mods.length - 1, mods.at(-1).lessons.length - 1), `${mods.length}.${mods.at(-1).lessons.length}`)
    assert.equal(initiallyExpanded(mods).size, 0, 'large courses start collapsed')
  }
  assert.equal(initiallyExpanded(course(6)).size, 6, 'small courses open fully')
})

test('keys follow the item, not its position, so reordering never misattaches editor state', () => {
  const mods = course(10)
  const before = mods[0].lessons.map(lessonKey)
  const moved = moveItem(mods[0].lessons, 0, 1)
  assert.deepEqual(moved.list.map(lessonKey), [before[1], before[0], ...before.slice(2)])
  assert.deepEqual([moved.position, moved.of], [2, 8])
  assert.equal(moveItem(mods[0].lessons, 0, -1), null)
  // Unsaved items get a uid once; saved ones keep their id key; nothing else changes.
  const withNew = [{ ...mods[0], lessons: [...mods[0].lessons, { title: 'new' }] }, { title: 'New module', lessons: [] }]
  const keyed = ensureKeys(withNew)
  assert.ok(lessonKey(keyed[0].lessons.at(-1)).startsWith('l-'))
  assert.ok(moduleKey(keyed[1]).startsWith('m-'))
  assert.equal(keyed[0].lessons[0], withNew[0].lessons[0], 'saved lessons untouched')
  assert.equal(ensureKeys(keyed), keyed, 'idempotent')
})

test('indicators and issues', () => {
  assert.deepEqual(lessonIssues({ title: '', lessonType: 'text', content: [] }), ['No title', 'No content yet'])
  assert.deepEqual(lessonIssues({ title: 'V', lessonType: 'video', externalUrl: '' }), ['No video link'])
  assert.deepEqual(lessonIssues({ title: 'A', lessonType: 'article' }), ['No article chosen'])
  assert.deepEqual(lessonIssues({ title: 'M', lessonType: 'text', content: [{ type: 'material' }, { type: 'audio', source: 'upload' }] }), ['2 file not chosen'])
  const s = lessonStats({ content: [{ type: 'quiz' }, { type: 'knowledgeCheck' }, { type: 'knowledgeCheck' }, { type: 'assignment' }, { type: 'audio', source: 'external' }, { type: 'video' }, { type: 'material', materialId: 3 }] })
  assert.deepEqual([s.quizzes, s.knowledgeChecks, s.assignments, s.audio, s.videos, s.materials, s.unresolvedMaterials], [1, 2, 1, 1, 1, 1, 0])
  const ms = moduleSummary({ title: '', lessons: [{ title: 'x', lessonType: 'text', content: [], durationMinutes: 30 }], assessment: { questions: [] } })
  assert.deepEqual([ms.untitled, ms.lessonsWithIssues, ms.minutes, ms.assessment.empty], [true, 1, 30, true])
  assert.equal(formatMinutes(0), null)
  assert.equal(formatMinutes(45), '45 min')
  assert.equal(formatMinutes(150), '2 h 30 min')
  assert.equal(formatMinutes(120), '2 h')
})

test('search and filters return lesson keys; no filter means show everything', () => {
  const mods = course(40)
  assert.equal(filterLessons(mods), null)
  assert.equal(filterLessons(mods, { query: 'lesson 3' }).size, 11) // 3, 30-39
  assert.equal(filterLessons(mods, { filter: 'preview' }).size, 1)
  assert.equal(filterLessons(mods, { filter: 'assessed' }).size, 10)
  assert.ok(filterLessons(mods, { filter: 'issues' }).size >= 5)
  assert.equal(filterLessons(mods, { query: 'zzz' }).size, 0)
})

test('the editor never mounts editors for collapsed lessons and keeps the payload field list explicit', () => {
  const editor = readFileSync(new URL('../pages/admin/AdminLearningProgramEditor.jsx', import.meta.url), 'utf8')
  const api = readFileSync(new URL('../api/learning.js', import.meta.url), 'utf8')
  assert.match(editor, /\{expanded && \(\s*<div id=\{bodyId\}/)
  assert.doesNotMatch(editor, /<LessonEditor\s+key=\{i\}/)
  assert.doesNotMatch(editor, /<ModuleEditor\s+key=\{i\}/)
  assert.doesNotMatch(api, /_uid/)
  assert.match(api, /lessons: \(m\.lessons \|\| \[\]\)\.map\(\(l\) => \(\{\s*id: l\.id \|\| undefined,/)
})

test('import file placeholders count as needing attention (C6)', async () => {
  const { lessonIssues, lessonStats } = await import('./curriculumOutline.js')
  const lesson = { title: 'L', lessonType: 'text', content: [{ type: 'highlight', title: 'File to add: X', importPlaceholder: 'file' }, { type: 'highlight', title: 'Note' }] }
  assert.equal(lessonStats(lesson).placeholders, 1)
  assert.ok(lessonIssues(lesson).includes('1 file placeholder to replace'))
})
