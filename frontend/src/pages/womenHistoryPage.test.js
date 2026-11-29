import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8')

test('route, Studio page and homepage module are wired', () => {
  assert.match(read('../routes/AppRoutes.jsx'), /path="\/women-who-shaped-history"/)
  assert.match(read('../routes/AppRoutes.jsx'), /path="women-who-shaped-history"/)
  assert.match(read('../constants/homepageModules.js'), /women_history:/)
  assert.match(read('./HomePage.jsx'), /women_history: ArticleCollectionModule/)
  const module = read('../components/home/ArticleCollectionModule.jsx')
  assert.match(module, /women_history: \{ section:/)
  assert.match(module, /url: '\/women-who-shaped-history'/)
})

test('landing page content is CMS-managed (no hardcoded women or stories)', () => {
  const src = read('./WomenHistoryPage.jsx')
  assert.match(src, /section\.title/)
  assert.match(src, /section\.featured/)
  assert.doesNotMatch(src, /Kachindamoto/)
  assert.match(src, /hero\.credit/) // image credit shown with the hero
})
