import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { programFormToPayload } from './learningProgramPayload.js'

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8')

const question = { id: 'q1', prompt: 'Is this kept?', kind: 'true_false', explanation: 'Yes.', options: [{ id: 'true', text: 'True', correct: true }, { id: 'false', text: 'False', correct: false }] }
const form = {
  title: 'Course', accessType: 'free', status: 'draft', heroMedia: { id: 42, mediaPath: '/media/x.jpg' },
  finalAssessmentQuestions: [question], finalAssessmentRequired: true, finalAssessmentPassingScore: '80',
  certificateTitle: '  Title  ', certificateSignatoryName: '', certificateSignatoryTitle: '', seoOgMedia: { id: 7 },
}

test('the cover and the final assessment are sent on every save', () => {
  const payload = programFormToPayload(form)
  assert.equal(payload.heroMediaId, 42)
  assert.deepEqual(payload.finalAssessment, [question]) // explanations and options untouched
  assert.equal(payload.finalAssessmentRequired, true)
  assert.equal(payload.finalAssessmentPassingScore, 80)
  assert.equal(payload.seo.ogImageMediaId, 7)
  assert.equal(payload.certificateTitle, 'Title')
})

test('removing the cover or every question is explicit', () => {
  const payload = programFormToPayload({ ...form, heroMedia: null, finalAssessmentQuestions: [] })
  assert.ok('heroMediaId' in payload)
  assert.equal(payload.heroMediaId, null)
  assert.deepEqual(payload.finalAssessment, [])
  assert.equal(JSON.parse(JSON.stringify(payload)).heroMediaId, null) // survives JSON (undefined would be dropped)
})

test('the form is mapped exactly once (regression: double mapping wiped covers)', () => {
  const api = read('../api/learning.js')
  assert.equal((api.match(/programFormToPayload\(form\)/g) || []).length, 2) // create + update, nothing else
  assert.doesNotMatch(api, /toApiPayload/)
  const editor = read('../pages/admin/AdminLearningProgramEditor.jsx')
  assert.match(editor, /const payload = \{ \.\.\.form, status: nextStatus \}/)
  assert.doesNotMatch(editor, /heroMediaId:/) // no second, editor-side mapping
})

test('learning pages show the stored image metadata', () => {
  const hero = read('../components/learning/LearningHeroImage.jsx')
  assert.match(hero, /alt=\{media\.altText \|\| ''\}/)
  assert.match(hero, /media\.caption/)
  assert.match(hero, /media\.credit/)
  assert.match(hero, /\[overflow-wrap:anywhere\]/)
  for (const page of ['../pages/LearningProgramDetailPage.jsx', '../pages/LearningPathDetailPage.jsx']) {
    assert.match(read(page), /<LearningHeroImage media=/)
  }
  assert.match(read('../components/cards/LearningProgramCard.jsx'), /alt=\{program\.heroMedia\?\.altText \|\| program\.title\}/)
})
