// Dear Sis, editorial series: poster media handling, homepage picks and the
// source wiring of the series archive (node --test, no DOM).
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { mediaAspect, isPortraitMedia, PORTRAIT_MAX_ASPECT } from './mediaAspect.js'
import { orderWithPicks } from './editorialPicks.js'

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8')

test('mediaAspect reads generated variants first, then the original size', () => {
  assert.equal(mediaAspect({ variants: { large: { width: 1200, height: 1500 } } }), 0.8)
  assert.equal(mediaAspect({ width: 1600, height: 900, variants: {} }), 1600 / 900)
  assert.equal(mediaAspect({ variants: { card: { width: 0, height: 0 } } }), null)
  assert.equal(mediaAspect(null), null)
})

test('a 4:5 poster and a square image count as portrait; landscape does not', () => {
  assert.equal(isPortraitMedia({ variants: { hero: { width: 1080, height: 1350 } } }), true)
  assert.equal(isPortraitMedia({ width: 1000, height: 1000 }), true)
  assert.equal(isPortraitMedia({ width: 1500, height: 1000 }), false)
  assert.equal(isPortraitMedia(undefined), false)
  assert.ok(PORTRAIT_MAX_ASPECT >= 1 && PORTRAIT_MAX_ASPECT < 1.5)
})

test('orderWithPicks puts editor picks first, in order, without duplicates', () => {
  const items = ['a', 'b', 'c', 'd'].map((slug) => ({ slug }))
  assert.deepEqual(orderWithPicks(items, ['c', 'missing', 'a']).map((a) => a.slug), ['c', 'a', 'b', 'd'])
  assert.deepEqual(orderWithPicks(items, []).map((a) => a.slug), ['a', 'b', 'c', 'd'])
})

test('image blocks: placeholder frame and uncropped portrait branch', () => {
  const src = read('../components/article/ArticleContent.jsx')
  assert.match(src, /block\.posterPlaceholder && !block\.media && !block\.mediaPath/)
  assert.match(src, /data-poster-placeholder=/)
  assert.match(src, /ratio <= PORTRAIT_MAX_ASPECT/)
  // The portrait branch never forces the 3:2 crop.
  const portrait = src.slice(src.indexOf('ratio <= PORTRAIT_MAX_ASPECT'), src.indexOf("aspect={3 / 2}"))
  assert.match(portrait, /object-contain/)
  assert.doesNotMatch(portrait, /object-cover/)
})

test('article cards show posters whole only where asked (posterAware)', () => {
  const src = read('../components/cards/ArticleCard.jsx')
  assert.match(src, /posterAware = false/)
  assert.match(src, /posterAware && isPortraitMedia\(article\.heroMedia\)/)
  assert.match(src, /aspect-\[4\/5\] w-full object-contain/)
})

test('series archive: pagination, topic filters, related coverage, empty archive noindex', () => {
  const src = read('../pages/SeriesDetailPage.jsx')
  assert.match(src, /<Pagination pagination=\{pagination\}/)
  assert.match(src, /query\.topic = topicFilter/)
  assert.match(src, /aria-label="Filter stories by topic"/)
  assert.match(src, /Explore related coverage/)
  assert.match(src, /emptyArchive \? 'noindex, follow'/)
  assert.match(src, /<ArticleCard key=\{a\.id\} article=\{a\} posterAware \/>/)
  assert.equal((src.match(/<h1\b/g) || []).length, 1)
})

test('homepage Series section: intro, eyebrow, tone, picks and archive link', () => {
  const module = read('../components/home/SeriesFeatureModule.jsx')
  assert.match(module, /subheading=\{module\.subheading \|\| seriesItem\.description\}/)
  assert.match(module, /eyebrow=\{module\.eyebrow \|\| 'Series'\}/)
  assert.match(module, /module\.tone === 'blush'/)
  assert.match(module, /viewAllHref=\{`\/series\/\$\{seriesItem\.slug\}`\}/)
  assert.match(module, /orderWithPicks\(res\.items, picks\)/)
  const fields = read('../components/cms/HomepageModuleFields.jsx')
  assert.match(fields, /Featured stories \(optional, shown first\)/)
  assert.match(fields, /\['blush', 'Soft blush'\]/)
})

test('an unpublished article preview is never indexable', () => {
  const src = read('../pages/ArticlePage.jsx')
  assert.match(src, /article\.status && article\.status !== 'published' \? 'noindex, nofollow'/)
})

// --- "Start here": the horizontal card shows a portrait poster whole ----------------------------

test('featured-story thumbnails: only portrait or square artwork gets the uncropped poster frame', () => {
  const poster = { variants: { thumbnail: { width: 256, height: 320 }, card: { width: 512, height: 640 } } }
  const landscape = { variants: { thumbnail: { width: 320, height: 213 }, card: { width: 640, height: 427 } } }
  const unknown = { id: 7, mediaPath: '/media/originals/x.webp' } // a reference without dimensions
  assert.equal(isPortraitMedia(poster), true)
  assert.equal(isPortraitMedia(landscape), false)
  // Missing dimensions never switch to the poster frame: the ordinary square
  // thumbnail (object-cover, no distortion) is kept.
  assert.equal(isPortraitMedia(unknown), false)
  assert.equal(isPortraitMedia({ width: 1080, height: 1350, variants: {} }), true)
})

test('the horizontal card frames a portrait hero at 4:5 without cropping and keeps landscape thumbnails square', () => {
  const card = read('../components/cards/ArticleCard.jsx')
  const horizontal = card.slice(card.indexOf("if (variant === 'horizontal')"), card.indexOf("if (variant === 'compact')"))
  assert.match(horizontal, /const poster = posterAware && isPortraitMedia\(article\.heroMedia\)/)
  assert.match(horizontal, /'aspect-\[4\/5\] w-full object-contain/)
  assert.match(horizontal, /aspect=\{poster \? 4 \/ 5 : 1\}/)
  // Landscape (and every caller that does not opt in) keeps the original square crop.
  assert.match(horizontal, /'aspect-square w-full object-cover transition-transform duration-500 group-hover:scale-105'/)
  assert.doesNotMatch(horizontal, /object-fill|object-scale-down/)
})

test('only the series archive opts its "Start here" card into poster framing', () => {
  assert.match(read('../pages/SeriesDetailPage.jsx'), /<ArticleCard article=\{featured\} variant="horizontal" posterAware \/>/)
  for (const path of ['../components/home/HeroModule.jsx', '../pages/TopicDetailPage.jsx']) {
    assert.match(read(path), /variant="horizontal" \/>/, `${path} keeps the ordinary horizontal card`)
  }
})
