// Platform hardening Batch B3: the editors' pre-save check, the same rules as
// backend/app/services/content_limits.py (block_problems). Returns readable
// sentences; an empty list means the content fits every limit.
import { ASSIGNMENT_WORD_RANGES, BLOCK_LIMITS, QUESTION_LIMITS, QUIZ_SETTING_RANGES } from '../constants/contentLimits.js'

const LABELS = {
  cta: 'Call to action', button: 'Button', relatedBlock: 'Related articles', keyTakeaways: 'Key takeaways', tryThis: 'Try this',
  reflection: 'Reflection', caseStudy: 'Case study', checklist: 'Checklist', knowledgeCheck: 'Knowledge check',
  resourceLink: 'Resource link', furtherReading: 'Further reading', summary: 'Summary', articleLink: 'Article link',
  video: 'Video', audio: 'Audio', material: 'Learning material', quiz: 'Quiz', assignment: 'Assignment',
}
const FIELD = { buttonLabel: 'button label', articleSlugs: 'articles' }
const SINGULAR = { items: 'item', prompts: 'prompt', questions: 'question', articleSlugs: 'article' }
const n = (x) => x.toLocaleString('en-GB')

const ENTITIES = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'", nbsp: ' ', '#39': "'" }
// Characters as the server counts them: tags removed, entities decoded.
export function plainLength(value) {
  if (typeof value !== 'string') return 0
  return value.replace(/<[^>]*>/g, '').replace(/&(#\d+|#x[0-9a-f]+|[a-z]+\d*);/gi, (m, e) => (ENTITIES[e.toLowerCase()] !== undefined || e.startsWith('#') ? 'x' : m)).length
}

const nonBlank = (v) => (Array.isArray(v) ? v.filter((s) => typeof s === 'string' && s.trim()) : [])

function toInt(value) {
  if (value === null || value === undefined || value === '' || value === false) return null
  const num = Number(value)
  return Number.isInteger(num) ? num : 'invalid'
}

export function questionProblems(questions, maxQuestions, where) {
  const out = []
  const list = Array.isArray(questions) ? questions : []
  if (list.length > maxQuestions) out.push(`${where}: ${list.length} questions; the limit is ${maxQuestions}.`)
  list.forEach((q, i) => {
    if (!q || typeof q !== 'object') return
    const at = `${where}, question ${i + 1}`
    for (const field of ['prompt', 'explanation', 'scenario']) {
      const len = plainLength(q[field])
      if (len > QUESTION_LIMITS[field]) out.push(`${at}: the ${field} is ${len} characters; the limit is ${QUESTION_LIMITS[field]}.`)
    }
    const options = Array.isArray(q.options) ? q.options : []
    if (q.kind !== 'true_false') {
      if (options.length > QUESTION_LIMITS.options) out.push(`${at}: ${options.length} answer options; the limit is ${QUESTION_LIMITS.options}.`)
      options.forEach((o, oi) => {
        const len = plainLength(o?.text)
        if (len > QUESTION_LIMITS.option) out.push(`${at}, option ${oi + 1}: ${len} characters; the limit is ${QUESTION_LIMITS.option}.`)
      })
    }
    const points = toInt(q.points)
    if (points !== null && (points === 'invalid' || points < 1 || points > 10)) out.push(`${at}: points must be a whole number from 1 to 10.`)
  })
  return out
}

export function quizSettingProblems(raw, where) {
  const out = []
  const labels = { passingScore: 'passing score', maxAttempts: 'maximum attempts', timeLimitMinutes: 'time limit (minutes)' }
  for (const [key, [low, high]] of Object.entries(QUIZ_SETTING_RANGES)) {
    const value = toInt(raw?.[key])
    if (value !== null && (value === 'invalid' || value < low || value > high)) out.push(`${where}: the ${labels[key]} must be a whole number from ${low} to ${high}.`)
  }
  return out
}

export function blockLimitProblems(blocks) {
  const out = []
  ;(Array.isArray(blocks) ? blocks : []).forEach((block, index) => {
    const spec = block && BLOCK_LIMITS[block.type]
    if (!spec) return
    const where = `Block ${index + 1} (${LABELS[block.type]})`
    for (const [field, limit] of Object.entries(spec.fields || {})) {
      const len = plainLength(block[field])
      if (len > limit) out.push(`${where}: the ${FIELD[field] || field} is ${n(len)} characters; the limit is ${n(limit)}.`)
    }
    for (const [field, [maxItems, maxLen]] of Object.entries(spec.lists || {})) {
      const values = nonBlank(block[field])
      if (values.length > maxItems) out.push(`${where}: ${values.length} ${FIELD[field] || field}; the limit is ${maxItems}.`)
      if (maxLen) values.forEach((v, i) => { const len = plainLength(v); if (len > maxLen) out.push(`${where}, ${SINGULAR[field] || 'item'} ${i + 1}: ${len} characters; the limit is ${maxLen}.`) })
    }
    if (spec.links) {
      const [maxLinks, labelLen] = spec.links
      const links = Array.isArray(block.links) ? block.links : []
      if (links.length > maxLinks) out.push(`${where}: ${links.length} links; the limit is ${maxLinks}.`)
      links.forEach((l, i) => { const len = plainLength(l?.label); if (len > labelLen) out.push(`${where}, link ${i + 1}: the label is ${len} characters; the limit is ${labelLen}.`) })
    }
    if (spec.questions) out.push(...questionProblems(block.questions, spec.questions, where))
    if (block.type === 'quiz') out.push(...quizSettingProblems(block, where))
    if (block.type === 'assignment') {
      const values = {}
      for (const [key, [low, high]] of Object.entries(ASSIGNMENT_WORD_RANGES)) {
        const value = toInt(block[key])
        values[key] = value
        if (value !== null && (value === 'invalid' || value < low || value > high)) out.push(`${where}: the ${key === 'minWords' ? 'minimum' : 'maximum'} words must be a whole number from ${n(low)} to ${n(high)}.`)
      }
      if (Number.isInteger(values.minWords) && Number.isInteger(values.maxWords) && values.minWords > values.maxWords) {
        out.push(`${where}: the minimum words (${n(values.minWords)}) is more than the maximum (${n(values.maxWords)}).`)
      }
    }
  })
  return out
}

// One message for a toast / error panel.
export function describeLimitProblems(problems, label = 'Content') {
  if (!problems.length) return null
  const more = problems.length > 1 ? ` (and ${problems.length - 1} more)` : ''
  return `${label}: ${problems[0]}${more} Nothing has been saved or cut off; shorten it, then save.`
}

// Every limit problem in a course curriculum (all modules, lessons and
// module assessments), each sentence prefixed with where it is.
export function curriculumLimitProblems(modules) {
  const out = []
  ;(modules || []).forEach((m, mi) => {
    const mod = `Module ${mi + 1}${m.title ? ` "${m.title}"` : ''}`
    ;(m.lessons || []).forEach((l, li) => {
      for (const p of blockLimitProblems(l.content)) out.push(`${mod}, lesson ${li + 1}${l.title ? ` "${l.title}"` : ''}: ${p}`)
    })
    if (m.assessment) {
      out.push(...quizSettingProblems(m.assessment, `${mod} assessment`))
      out.push(...questionProblems(m.assessment.questions, BLOCK_LIMITS.quiz.questions, `${mod} assessment`))
    }
  })
  return out
}
