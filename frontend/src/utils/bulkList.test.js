// Run with: node --test src/utils/bulkList.test.js
import test from 'node:test'
import assert from 'node:assert/strict'
import { applyBulkList, existingItemCount, parseBulkList } from './bulkList.js'
import { resolveListStarts } from './listNumbering.js'

test('plain multiline text: one item per line, order kept, blanks and CRLF handled', () => {
  const r = parseBulkList('First idea\r\n\r\n  Second idea  \r\nThird idea\n\n')
  assert.deepEqual(r.items, ['First idea', 'Second idea', 'Third idea'])
  assert.equal(r.ordered, false)
  assert.equal(r.start, null)
})

test('bullet markers from chat tools, Word, Docs and web pages are removed', () => {
  const text = ['- hyphen', '* asterisk', '+ plus', '• dot', '▪ square', '■ big square', '– en dash', '— em dash', 'o\tword sub-bullet', '·middle dot', '- [ ] task box', '✓ done'].join('\n')
  assert.deepEqual(parseBulkList(text).items, ['hyphen', 'asterisk', 'plus', 'dot', 'square', 'big square', 'en dash', 'em dash', 'word sub-bullet', 'middle dot', 'task box', 'done'])
})

test('meaningful leading characters are kept', () => {
  const r = parseBulkList('-5 °C overnight\n*Note* kept\n2024 was a big year\n1990s trends\nopen question')
  assert.deepEqual(r.items, ['-5 °C overnight', '*Note* kept', '2024 was a big year', '1990s trends', 'open question'])
})

test('numbered prefixes 1. 1) (1) 25. 100) are removed and the start is detected', () => {
  const r = parseBulkList('7. Develop your leadership skills.\n8) Communicate your achievements.\n9. Seek constructive feedback.')
  assert.deepEqual(r.items, ['Develop your leadership skills.', 'Communicate your achievements.', 'Seek constructive feedback.'])
  assert.equal(r.ordered, true)
  assert.equal(r.start, 7)
  assert.equal(r.sequential, true)
  assert.deepEqual(parseBulkList('25. a\n100) b\n(3) c').items, ['a', 'b', 'c'])
})

test('gaps or repeats in pasted numbers are reported as not sequential', () => {
  const r = parseBulkList('1. a\n3. b\n3. c')
  assert.equal(r.ordered, true)
  assert.equal(r.sequential, false)
})

test('mixed markers: bullets and numbers together are not treated as an ordered paste', () => {
  const r = parseBulkList('1. one\n- two\n• three')
  assert.deepEqual(r.items, ['one', 'two', 'three'])
  assert.equal(r.ordered, false)
})

test('text is escaped; **bold** and https links become inline markup', () => {
  const r = parseBulkList('- **Bold** & <b>raw</b>\n- See [WSF](https://example.org/a)\n- [bad](javascript:alert(1))')
  assert.equal(r.items[0], '<strong>Bold</strong> &amp; &lt;b&gt;raw&lt;/b&gt;')
  assert.equal(r.items[1], 'See <a href="https://example.org/a">WSF</a>')
  assert.equal(r.items[2], '[bad](javascript:alert(1))')
})

test('empty input gives no items', () => {
  assert.deepEqual(parseBulkList('').items, [])
  assert.deepEqual(parseBulkList(' \n\r\n - \n•').items, [])
  assert.equal(parseBulkList('').ordered, false)
})

test('long lists: 100, 200 and 500 items, nothing truncated', () => {
  for (const n of [100, 200, 500]) {
    const text = Array.from({ length: n }, (_, i) => `${i + 1}. Fictional item ${i + 1}`).join('\n')
    const r = parseBulkList(text)
    assert.equal(r.items.length, n)
    assert.equal(r.items[n - 1], `Fictional item ${n}`)
    const block = applyBulkList({ type: 'list', style: 'bullet', items: [''] }, r, { mode: 'replace' })
    assert.equal(block.items.length, n)
  }
})

test('append keeps existing items; replace swaps them; blank placeholders dropped', () => {
  const block = { type: 'list', style: 'bullet', items: ['Existing', '<strong></strong>'] }
  const parsed = parseBulkList('- New one\n- New two')
  assert.deepEqual(applyBulkList(block, parsed, { mode: 'append' }).items, ['Existing', 'New one', 'New two'])
  assert.deepEqual(applyBulkList(block, parsed, { mode: 'replace' }).items, ['New one', 'New two'])
  assert.equal(existingItemCount(block), 1)
  assert.equal(existingItemCount({ items: [''] }), 0)
})

test('numbering mode changes only when asked', () => {
  const parsed = parseBulkList('7. a\n8. b')
  const bullet = { type: 'list', style: 'bullet', items: [''] }
  assert.equal(applyBulkList(bullet, parsed).style, 'bullet')
  const asNumbered = applyBulkList(bullet, parsed, { numbered: true })
  assert.equal(asNumbered.style, 'number')
  assert.equal(asNumbered.numberingMode, 'continue')
  const restart = { type: 'list', style: 'number', numberingMode: 'restart', items: [''] }
  assert.equal(applyBulkList(restart, parsed).numberingMode, 'restart')
  const kept = applyBulkList(restart, parsed, { keepStart: true })
  assert.equal(kept.numberingMode, 'custom')
  assert.equal(kept.startNumber, 7)
})

test('later Continue lists renumber after a bulk paste lengthens an earlier list', () => {
  const first = { type: 'list', style: 'number', numberingMode: 'restart', items: ['a', 'b', 'c'] }
  const later = { type: 'list', style: 'number', numberingMode: 'continue', items: ['x'] }
  const doc = [first, { type: 'paragraph', text: 'Between' }, later]
  assert.deepEqual(resolveListStarts(doc), [1, null, 4])
  const longer = applyBulkList(first, parseBulkList('d\ne\nf'), { mode: 'append' })
  assert.deepEqual(resolveListStarts([longer, doc[1], later]), [1, null, 7])
  const shorter = applyBulkList(first, parseBulkList('only'), { mode: 'replace' })
  assert.deepEqual(resolveListStarts([shorter, doc[1], later]), [1, null, 2])
})
