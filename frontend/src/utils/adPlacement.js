// AdSense Phase 4: where the in-article units go in one article body. Pure.
//
// A unit only ever sits BETWEEN two top-level content blocks, so it can never
// split a heading, quote, table, caption, list or FAQ. On top of that:
//   - it follows a paragraph (never a heading, image, quote or table), and
//     never one that introduces what comes next (ends with ":");
//   - the block after it is not interactive (buttons, calls to action,
//     newsletter sign-up, related/article cards, sponsor block, FAQ), so an
//     ad never sits beside something a reader taps;
//   - in-article 1 comes after the 3rd substantive paragraph (25+ words, the
//     same threshold the server's eligibility check uses), with enough text
//     still to come that it is not crammed against the end;
//   - in-article 2 exists only in long-form articles, near the end (before
//     the sources list), with plenty of reading between the two units.

export const SUBSTANTIVE_WORDS = 25
export const FIRST_AFTER_PARAGRAPHS = 3
export const MIN_WORDS_AFTER_FIRST = 150
export const LONG_FORM_WORDS = 1500
export const MIN_WORDS_BETWEEN = 600

export const INTERACTIVE_BLOCKS = Object.freeze([
  'button',
  'cta',
  'newsletterCta',
  'relatedBlock',
  'articleCard',
  'sponsorBlock',
  'faq',
  'ad',
])

const TEXT_BLOCKS = new Set(['paragraph', 'heading', 'blockquote', 'pullquote', 'highlight', 'list'])
const WORD_RE = /[\p{L}\p{N}]+(?:['\u2019-][\p{L}\p{N}]+)*/gu

function plain(value) {
  return typeof value === 'string' ? value.replace(/<[^>]*>/g, ' ').replace(/&[a-z#0-9]+;/gi, ' ') : ''
}

export function countWords(value) {
  return (plain(value).match(WORD_RE) || []).length
}

export function blockWords(block) {
  if (!block || !TEXT_BLOCKS.has(block.type)) return 0
  const items = Array.isArray(block.items) ? block.items : []
  return countWords(block.text) + items.reduce((n, item) => n + countWords(item), 0)
}

function boundaryOk(blocks, i) {
  const block = blocks[i]
  if (block?.type !== 'paragraph') return false
  if (/:\s*$/.test(plain(block.text))) return false
  const next = blocks[i + 1]
  return !next || !INTERACTIVE_BLOCKS.includes(next.type)
}

/**
 * {inArticle1, inArticle2}: the index of the block each unit follows, or
 * null where the article has no suitable spot.
 */
export function planInArticleAds(blocks) {
  const list = Array.isArray(blocks) ? blocks : []
  const words = list.map(blockWords)
  const total = words.reduce((a, b) => a + b, 0)
  const after = [] // words after block i
  let rest = total
  for (let i = 0; i < list.length; i += 1) {
    rest -= words[i]
    after[i] = rest
  }

  let first = null
  let substantive = 0
  for (let i = 0; i < list.length; i += 1) {
    if (list[i]?.type === 'paragraph' && words[i] >= SUBSTANTIVE_WORDS) substantive += 1
    if (substantive < FIRST_AFTER_PARAGRAPHS) continue
    if (after[i] < MIN_WORDS_AFTER_FIRST) break
    if (boundaryOk(list, i)) {
      first = i
      break
    }
  }

  let second = null
  if (first !== null && total >= LONG_FORM_WORDS) {
    for (let i = list.length - 1; i > first; i -= 1) {
      // words after the first unit, up to and including block i
      if (after[first] - after[i] < MIN_WORDS_BETWEEN) break
      if (boundaryOk(list, i)) {
        second = i
        break
      }
    }
  }
  return { inArticle1: first, inArticle2: second }
}
