import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { buildLegalToc, currentSectionId, isPolicyDocument, legalDateLines } from './legalDocument.js'

// A 106-block policy like the Editorial Policy fixture: H2 sections, H3
// subsections, H4 details, duplicate headings and an empty heading block.
function longPolicy(sections = 12) {
  const blocks = []
  for (let s = 1; s <= sections; s += 1) {
    blocks.push({ type: 'heading', level: 2, text: `Section ${s}` })
    blocks.push({ type: 'paragraph', text: 'Body' })
    blocks.push({ type: 'heading', level: 3, text: 'Details' }) // repeated in every section
    blocks.push({ type: 'paragraph', text: 'More' })
    blocks.push({ type: 'heading', level: 4, text: 'Examples' })
    for (let p = 0; p < 4; p += 1) blocks.push({ type: 'paragraph', text: `P${p}` })
  }
  blocks.splice(3, 0, { type: 'heading', level: 2, text: '   ' }) // empty heading block
  return blocks
}

test('long policy: H2/H3 contents, every heading anchored uniquely, empty headings never shift anchors', () => {
  const blocks = longPolicy(12)
  assert.ok(blocks.length >= 106)
  const { entries, idByIndex, sectionIds } = buildLegalToc(blocks)
  assert.equal(entries.length, 24)
  assert.ok(entries.every((e) => e.level === 2 || e.level === 3))
  assert.equal(sectionIds.length, 12)
  const ids = [...idByIndex.values()]
  assert.equal(new Set(ids).size, ids.length, 'unique anchors')
  assert.equal(ids.length, 36, 'H4 headings keep anchors')
  assert.deepEqual(ids.filter((id) => id.startsWith('details')).slice(0, 3), ['details', 'details-2', 'details-3'])
  // The block after the empty heading still maps to its own heading.
  const idx = blocks.findIndex((b) => b.text === 'Details')
  assert.equal(idByIndex.get(idx), 'details')
  assert.equal(idByIndex.has(3), false)
  // Stable: the same content always gives the same anchors.
  assert.deepEqual([...buildLegalToc(longPolicy(12)).idByIndex.values()], ids)
})

test('dates: effective and last reviewed are separate and only shown when set', () => {
  assert.deepEqual(legalDateLines({}), [])
  assert.deepEqual(legalDateLines({ effectiveDate: '2026-11-01' }).map((d) => d.label), ['Effective date'])
  assert.deepEqual(legalDateLines({ effectiveDate: '2026-11-01', lastReviewedOn: '2026-12-01' }).map((d) => d.label), ['Effective date', 'Last reviewed'])
})

test('a general page becomes a policy document only with an effective date', () => {
  assert.equal(isPolicyDocument({ pageType: 'general' }), false)
  assert.equal(isPolicyDocument({ pageType: 'general', effectiveDate: '2026-12-01' }), true)
  assert.equal(isPolicyDocument({ pageType: 'system' }), true)
})

test('current section follows the reading line', () => {
  const pos = [{ id: 'a', top: -400 }, { id: 'b', top: 100 }, { id: 'c', top: 900 }]
  assert.equal(currentSectionId(pos), 'b')
  assert.equal(currentSectionId([{ id: 'a', top: 500 }]), 'a')
  assert.equal(currentSectionId([]), null)
})

test('layout: no hero image, print hides navigation, contents marks the current section', () => {
  const layout = readFileSync(new URL('../components/pages/LegalPageLayout.jsx', import.meta.url), 'utf8')
  const legal = readFileSync(new URL('../pages/LegalPage.jsx', import.meta.url), 'utf8')
  const css = readFileSync(new URL('../index.css', import.meta.url), 'utf8')
  assert.doesNotMatch(legal, /heroMedia=/)
  assert.match(layout, /aria-current=\{activeId === h\.id \? 'location'/)
  assert.match(layout, /data-legal-document/)
  assert.match(css, /@media print[\s\S]*\[data-legal-document\] \[data-print-hide\]/)
})
