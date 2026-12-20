import { test } from 'node:test'
import assert from 'node:assert/strict'
import { countWords, planInArticleAds } from './adPlacement.js'

const words = (n, tail = '.') => `${Array.from({ length: n }, (_, i) => `word${i}`).join(' ')}${tail}`
const p = (n, tail) => ({ type: 'paragraph', text: words(n, tail) })
const h = (text = 'A heading') => ({ type: 'heading', text, level: 2 })

test('word counting ignores markup and entities', () => {
  assert.equal(countWords('<strong>Two</strong> words&nbsp;'), 2)
  assert.equal(countWords("Women's futures"), 2)
  assert.equal(countWords(undefined), 0)
})

test('short article: one unit after the 3rd substantive paragraph, no second', () => {
  const blocks = Array.from({ length: 10 }, () => p(50)) // the fictional solar story: 500 words
  assert.deepEqual(planInArticleAds(blocks), { inArticle1: 2, inArticle2: null })
})

test('short paragraphs do not count as substantive', () => {
  const blocks = [p(10), p(50), p(10), p(50), p(50), p(50), p(50), p(50), p(50)]
  assert.equal(planInArticleAds(blocks).inArticle1, 4)
})

test('never after a heading, never before an interactive block, never after a lead-in', () => {
  const blocks = [p(50), p(50), p(50), { type: 'button', text: 'Join' }, p(50, ':'), { type: 'list', items: ['a', 'b'] }, h(), p(50), p(50), p(50), p(50)]
  // 2 is followed by a button; 4 introduces a list; 5 is a list; 6 a heading: first fit is 7.
  assert.equal(planInArticleAds(blocks).inArticle1, 7)
})

test('a quote, table or image is never split and never directly precedes the unit', () => {
  const blocks = [p(50), p(50), p(50), { type: 'pullquote', text: words(30) }, { type: 'table', rows: [] }, p(50), p(60), p(60), p(60)]
  // 2 then pullquote: allowed (pullquote is not interactive) -> after 2.
  assert.equal(planInArticleAds(blocks).inArticle1, 2)
  const alt = [p(50), p(50), { type: 'image' }, p(50), { type: 'newsletterCta' }, p(50), p(60), p(60), p(60)]
  assert.equal(planInArticleAds(alt).inArticle1, 5)
})

test('too little left after the 3rd paragraph: no unit at all', () => {
  assert.deepEqual(planInArticleAds([p(50), p(50), p(50), p(40)]), { inArticle1: null, inArticle2: null })
  assert.deepEqual(planInArticleAds([p(50), p(50)]), { inArticle1: null, inArticle2: null })
  assert.deepEqual(planInArticleAds([]), { inArticle1: null, inArticle2: null })
  assert.deepEqual(planInArticleAds(undefined), { inArticle1: null, inArticle2: null })
})

test('long-form: second unit near the end, far from the first', () => {
  const blocks = [...Array.from({ length: 24 }, (_, i) => (i % 6 === 5 ? h() : p(80)))]
  const plan = planInArticleAds(blocks)
  assert.equal(plan.inArticle1, 2)
  assert.equal(plan.inArticle2, 22) // last paragraph that is followed by nothing interactive
  const between = blocks.slice(plan.inArticle1 + 1, plan.inArticle2 + 1).reduce((n, b) => n + countWords(b.text), 0)
  assert.ok(between >= 600, String(between))
})

test('long-form ending in a call to action: second unit stays clear of it', () => {
  const blocks = [...Array.from({ length: 22 }, () => p(80)), { type: 'cta', text: 'Join the Circle' }]
  const plan = planInArticleAds(blocks)
  assert.equal(plan.inArticle2, 20) // 21 is followed by the CTA
})

test('under the long-form threshold: no second unit', () => {
  const blocks = Array.from({ length: 18 }, () => p(80)) // 1440 words
  assert.equal(planInArticleAds(blocks).inArticle2, null)
})

test('not enough reading between the two units: no second unit', () => {
  // Long-form by word count, but most of it is a list before the first unit:
  // every boundary after the first unit is under 600 words away from it.
  const blocks = [{ type: 'list', items: [words(1500)] }, ...Array.from({ length: 9 }, () => p(30))]
  const plan = planInArticleAds(blocks)
  assert.equal(plan.inArticle1, 3)
  assert.equal(plan.inArticle2, null)
})
