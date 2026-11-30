import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { AUDIENCE_LABEL, LEVEL_LABEL } from './learning.js'

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8')

test('audience labels cover every backend audience type', () => {
  const backend = read('../../../backend/app/models/learning.py')
  const block = backend.slice(backend.indexOf('AUDIENCE_TYPES = ('), backend.indexOf(')', backend.indexOf('AUDIENCE_TYPES = (')))
  for (const key of block.match(/"([a-z_]+)"/g).map((k) => k.replaceAll('"', ''))) assert.ok(AUDIENCE_LABEL[key], key)
  assert.equal(LEVEL_LABEL.beginner, 'Beginner')
})

test('landing page and cards use real facts only', () => {
  const page = read('../pages/LearningProgramDetailPage.jsx')
  assert.match(page, /Who this course is for/)
  assert.match(page, /function RelatedCourses/)
  assert.doesNotMatch(page, /rating|testimonial|students enrolled/i)
  const card = read('../components/cards/LearningProgramCard.jsx')
  assert.match(card, /program\.certificateAvailable \? 'Certificate' : null/)
})
