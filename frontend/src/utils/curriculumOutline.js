// Hardening Batch C5: large-curriculum helpers (20-72+ lessons). Pure, so
// the outline, its numbering, totals, indicators and filter are unit-tested.
// Nothing here changes what is saved: toCurriculumPayload (api/learning.js)
// sends an explicit field list, so the client-only `_uid` never reaches the
// server.

let counter = 0
export function newUid(prefix = 'new') {
  counter += 1
  return `${prefix}-${Date.now().toString(36)}-${counter}`
}

// Stable React keys: a saved item keeps its database id; an unsaved one
// gets a client-only uid when it is created. Keys never depend on position,
// so reordering never moves an open editor's state onto another lesson.
// null when an unsaved item has no uid yet (callers fall back to position).
export function moduleKey(module) {
  return module.id != null ? `m${module.id}` : module._uid || null
}
export function lessonKey(lesson) {
  return lesson.id != null ? `l${lesson.id}` : lesson._uid || null
}

// Gives every unsaved item (no id, no uid) a uid; returns the same array
// when nothing changed so React state is not replaced needlessly.
export function ensureKeys(modules) {
  let changed = false
  const next = (modules || []).map((m) => {
    let mod = m
    if (m.id == null && !m._uid) {
      mod = { ...m, _uid: newUid('m') }
      changed = true
    }
    let lessonsChanged = false
    const lessons = (mod.lessons || []).map((l) => {
      if (l.id == null && !l._uid) {
        lessonsChanged = true
        return { ...l, _uid: newUid('l') }
      }
      return l
    })
    if (lessonsChanged) {
      changed = true
      mod = { ...mod, lessons }
    }
    return mod
  })
  return changed ? next : modules
}

const blocksOf = (lesson) => (Array.isArray(lesson?.content) ? lesson.content : [])

export function lessonStats(lesson) {
  const stats = { blocks: 0, materials: 0, audio: 0, videos: 0, knowledgeChecks: 0, quizzes: 0, assignments: 0, unresolvedMaterials: 0, placeholders: 0 }
  for (const b of blocksOf(lesson)) {
    if (!b || typeof b !== 'object') continue
    stats.blocks += 1
    if (b.type === 'material') {
      stats.materials += 1
      if (!b.materialId) stats.unresolvedMaterials += 1
    }
    if (b.type === 'audio') {
      stats.audio += 1
      if (b.source === 'upload' && !b.materialId) stats.unresolvedMaterials += 1
    }
    if (b.type === 'video') stats.videos += 1
    if (b.type === 'knowledgeCheck') stats.knowledgeChecks += 1
    if (b.type === 'quiz') stats.quizzes += 1
    if (b.type === 'assignment') stats.assignments += 1
    // Batch C6: a file an import could not bring (blocks publishing).
    if (b.type === 'highlight' && b.importPlaceholder) stats.placeholders += 1
  }
  return stats
}

const hasText = (v) => typeof v === 'string' && v.trim() !== ''

// What still needs doing before this lesson is useful to a learner.
// Advisory only: saving is never blocked by these (the server validates).
export function lessonIssues(lesson) {
  const issues = []
  if (!hasText(lesson.title)) issues.push('No title')
  const type = lesson.lessonType || 'text'
  const stats = lessonStats(lesson)
  if ((type === 'text' || type === 'activity') && stats.blocks === 0) issues.push('No content yet')
  if ((type === 'video' || type === 'recording') && !hasText(lesson.externalUrl)) issues.push('No video link')
  if (type === 'article' && !lesson.articleSlug) issues.push('No article chosen')
  if (type === 'resource' && !lesson.resourceSlug) issues.push('No resource chosen')
  if (type === 'external_link' && !hasText(lesson.externalUrl)) issues.push('No link')
  if (stats.unresolvedMaterials) issues.push(`${stats.unresolvedMaterials} file not chosen`)
  if (stats.placeholders) issues.push(`${stats.placeholders} file placeholder${stats.placeholders === 1 ? '' : 's'} to replace`)
  return issues
}

const minutes = (v) => {
  const n = Number(v)
  return Number.isFinite(n) && n > 0 ? n : 0
}

export function formatMinutes(total) {
  if (!total) return null
  const h = Math.floor(total / 60)
  const m = Math.round(total % 60)
  if (!h) return `${m} min`
  return m ? `${h} h ${m} min` : `${h} h`
}

export function moduleSummary(module) {
  const lessons = module.lessons || []
  let mins = 0
  let missingDuration = 0
  let issues = 0
  for (const l of lessons) {
    if (minutes(l.durationMinutes)) mins += minutes(l.durationMinutes)
    else missingDuration += 1
    if (lessonIssues(l).length) issues += 1
  }
  const questions = module.assessment ? (module.assessment.questions || []).length : 0
  return {
    lessons: lessons.length,
    minutes: mins,
    missingDuration,
    lessonsWithIssues: issues,
    untitled: !hasText(module.title),
    assessment: module.assessment ? { questions, empty: questions === 0 } : null,
  }
}

export function programSummary(modules) {
  const list = modules || []
  const totals = { modules: list.length, lessons: 0, minutes: 0, missingDuration: 0, lessonsWithIssues: 0, assessments: 0 }
  for (const m of list) {
    const s = moduleSummary(m)
    totals.lessons += s.lessons
    totals.minutes += s.minutes
    totals.missingDuration += s.missingDuration
    totals.lessonsWithIssues += s.lessonsWithIssues
    if (s.assessment) totals.assessments += 1
  }
  return totals
}

// "2.3": module 2, lesson 3 (1-based, in the current order).
export function lessonNumber(moduleIndex, lessonIndex) {
  return `${moduleIndex + 1}.${lessonIndex + 1}`
}

export const CURRICULUM_FILTERS = [
  { value: 'all', label: 'All lessons' },
  { value: 'issues', label: 'Needs attention' },
  { value: 'assessed', label: 'With quiz or knowledge check' },
  { value: 'assignments', label: 'With assignment' },
  { value: 'materials', label: 'With files or audio' },
  { value: 'preview', label: 'Free preview' },
]

function matchesFilter(lesson, filter) {
  const s = lessonStats(lesson)
  switch (filter) {
    case 'issues': return lessonIssues(lesson).length > 0
    case 'assessed': return s.quizzes + s.knowledgeChecks > 0
    case 'assignments': return s.assignments > 0
    case 'materials': return s.materials + s.audio > 0
    case 'preview': return !!lesson.isPreview
    default: return true
  }
}

// -> null when nothing is filtered, else the Set of lesson keys that match.
export function filterLessons(modules, { query = '', filter = 'all' } = {}) {
  const q = query.trim().toLowerCase()
  if (!q && filter === 'all') return null
  const keys = new Set()
  for (const m of modules || []) {
    for (const l of m.lessons || []) {
      const text = `${l.title || ''} ${l.summary || ''}`.toLowerCase()
      if ((!q || text.includes(q)) && matchesFilter(l, filter)) keys.add(lessonKey(l))
    }
  }
  return keys
}

// Collapsed by default once a course is large, so a 72-lesson course does
// not mount 72 block editors at once; small courses open fully as before.
export const EXPAND_ALL_UP_TO = 8
export function initiallyExpanded(modules) {
  const total = (modules || []).reduce((n, m) => n + (m.lessons || []).length, 0)
  if (total > EXPAND_ALL_UP_TO) return new Set()
  const keys = new Set()
  for (const m of modules || []) for (const l of m.lessons || []) keys.add(lessonKey(l))
  return keys
}

// Moves one item and says where it went, for the screen-reader announcement.
export function moveItem(list, index, dir) {
  const target = index + dir
  if (target < 0 || target >= list.length) return null
  const next = [...list]
  ;[next[index], next[target]] = [next[target], next[index]]
  return { list: next, position: target + 1, of: list.length }
}
