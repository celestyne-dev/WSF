import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { LESSON_BLOCK_TYPES, DEFAULT_CONTENT_BLOCK_TYPES } from '../../constants/contentBlockTypes.js'
import { programFormToPayload } from '../../utils/learningProgramPayload.js'

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8')
const editor = read('../cms/ArticleBlockEditor.jsx')
const renderers = read('./learningRenderers.js')
const sanitizers = read('../../../../backend/app/services/content_blocks.py')
const learningOnly = LESSON_BLOCK_TYPES.filter((t) => !DEFAULT_CONTENT_BLOCK_TYPES.includes(t))

test('every lesson block type has an editor, a learner renderer and a server sanitiser', () => {
  for (const type of LESSON_BLOCK_TYPES) assert.match(editor, new RegExp(`\\n  ${type}: \\{ label:`), `editor for ${type}`)
  for (const type of learningOnly) {
    assert.match(renderers, new RegExp(`\\n  ${type}: `), `renderer for ${type}`)
    assert.match(sanitizers, new RegExp(`"${type}": _sanitize_`), `sanitiser for ${type}`)
  }
})

test('every lesson type offers lesson blocks (written notes beside video and recordings)', () => {
  const page = read('../../pages/admin/AdminLearningProgramEditor.jsx')
  assert.match(page, /Notes and supporting content/)
  assert.doesNotMatch(page, /\(lesson\.lessonType === 'text' \|\| lesson\.lessonType === 'activity'\) && <LessonContentEditor/)
})

test('primary format: chosen value is sent, Automatic is an explicit null, audio is offered (Phase 5)', () => {
  assert.equal(programFormToPayload({ title: 'C', primaryFormat: 'mixed' }).primaryFormat, 'mixed')
  const automatic = programFormToPayload({ title: 'C', primaryFormat: '' })
  assert.ok('primaryFormat' in automatic)
  assert.equal(automatic.primaryFormat, null)
  const page = read('../../pages/admin/AdminLearningProgramEditor.jsx')
  assert.match(page, /<option value="audio">Audio-based<\/option>/)
  assert.doesNotMatch(page, /value="audio" disabled/)
})

test('video blocks store a link only, use the consent-gated player and state what they do not protect', () => {
  assert.ok(LESSON_BLOCK_TYPES.includes('video'))
  const blocks = read('./LearningBlocks.jsx')
  assert.match(blocks, /<VideoEmbed title=/)
  assert.doesNotMatch(blocks, /dangerouslySetInnerHTML=\{\{ __html: block\.(url|embedUrl)/)
  assert.match(editor, /does not protect paid content/)
  assert.match(editor, /watching is not tracked/)
})

test('learning materials: link only through the access endpoint, Studio panel and picker', () => {
  assert.ok(LESSON_BLOCK_TYPES.includes('material'))
  const blocks = read('./LearningBlocks.jsx')
  assert.match(blocks, /requestLearningMaterialDownload\(lessonId, block\.materialId\)/)
  assert.doesNotMatch(blocks, /\/media\//)
  const api = read('../../api/learning.js')
  assert.match(api, /\/learning\/lessons\/\$\{lessonId\}\/materials\/\$\{materialId\}\/access/)
  const page = read('../../pages/admin/AdminLearningProgramEditor.jsx')
  assert.match(page, /<LearningMaterialsContext\.Provider/)
  assert.match(page, /accept="\.pdf,\.docx,\.xlsx,\.pptx,\.mp3,\.m4a"/)
  assert.match(editor, /useContext\(LearningMaterialsContext\)/)
})
