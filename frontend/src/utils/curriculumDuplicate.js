// Hardening Batch C7: duplicate modules, lessons and blocks inside the
// editor's UNSAVED draft. Pure, so the rules are unit-tested:
// - copies never carry a database id (the server creates new rows on save)
//   and get a client-only uid; block ids that identify graded work or media
//   (quiz, assignment, video, audio) are regenerated, so attempts and
//   submissions recorded against the original never attach to the copy;
// - copies never grant access: free preview is off and file/audio blocks are
//   not public;
// - learner records (progress, attempts, submissions, certificates,
//   purchases) live in other tables and are never part of a draft, so they
//   cannot be copied;
// - references to this course's own files, articles and resources are kept
//   (legitimate content references).
import { newUid } from './curriculumOutline.js'

const REGENERATED_ID_TYPES = new Set(['quiz', 'assignment', 'video', 'audio'])
const clone = (value) => JSON.parse(JSON.stringify(value ?? null))

function newBlockId(type) {
  return `${type}-${Math.random().toString(36).slice(2, 12).padEnd(10, '0')}`
}

export function duplicateBlock(block) {
  const copy = clone(block)
  if (!copy || typeof copy !== 'object') return copy
  if (REGENERATED_ID_TYPES.has(copy.type)) copy.id = newBlockId(copy.type)
  if (copy.type === 'material' || copy.type === 'audio') copy.public = false
  return copy
}

export function duplicateBlocks(blocks) {
  return (Array.isArray(blocks) ? blocks : []).map(duplicateBlock)
}

const copyTitle = (title) => {
  const t = String(title || '').trim()
  const next = t ? `${t} (copy)` : 'Untitled (copy)'
  return next.length > 200 ? `${next.slice(0, 193)} (copy)` : next
}

export function duplicateLesson(lesson) {
  const { id: _id, _uid: _old, ...rest } = clone(lesson)
  return {
    ...rest,
    _uid: newUid('l'),
    title: copyTitle(lesson.title),
    isPreview: false,
    content: duplicateBlocks(lesson.content),
  }
}

export function duplicateModule(module) {
  const { id: _id, _uid: _old, ...rest } = clone(module)
  return {
    ...rest,
    _uid: newUid('m'),
    title: copyTitle(module.title),
    assessment: module.assessment ? clone(module.assessment) : null,
    lessons: (module.lessons || []).map(duplicateLesson),
  }
}

export const MAX_NEW_LESSONS = 20

// Several empty draft lessons, titled so the curriculum can be saved at once
// ("Lesson 4", "Lesson 5", … continuing the module's count).
export function emptyLessons(count, existing = 0) {
  const n = Math.max(1, Math.min(MAX_NEW_LESSONS, Math.floor(Number(count) || 0)))
  return Array.from({ length: n }, (_, i) => ({
    _uid: newUid('l'), title: `Lesson ${existing + i + 1}`, lessonType: 'text', summary: '', content: [],
    articleSlug: null, resourceSlug: null, externalUrl: '', durationMinutes: '', isPreview: false,
  }))
}

// Insert `item` right after index `i`.
export function insertAfter(list, i, item) {
  const next = [...list]
  next.splice(i + 1, 0, item)
  return next
}
