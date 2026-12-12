// Bulk paste for List blocks: turns pasted text (one item per line, from
// ChatGPT, Claude, Word, Google Docs, plain text or a web page) into list
// items. Leading bullet markers and "1." / "1)" numbers are removed; the
// item text is kept. Items are inline HTML (the same model as a typed list
// item), so the text is escaped and only **bold** / __bold__ and
// [text](https://…) links are turned into markup — the server sanitizer
// still has the final say. Nothing here limits how many items there are.

// Bullets that need a following space (so "-5 °C" or "*note" stay text).
const SPACED_BULLETS = /^(?:[-*+–—]|o(?=\t))[ \t ]+/
// Symbol bullets Word, Docs and web pages use; the space after is optional.
const SYMBOL_BULLETS = /^[•◦▪▫■□●○‣⁃·∙►▸▶➢➤➔→✓✔✗✘☐☑☒◆◇♦❖][ \t ]*/
// "1." "1)" "(1)" "25." "100)" followed by a space.
const NUMBERED = /^\(?(\d{1,6})[.)][ \t ]+/
// A Markdown task box left after the bullet: "[ ]" or "[x]".
const TASK_BOX = /^\[[ xX]\][ \t ]+/

function escapeHtml(text) {
  return text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
}

export function inlineFromPlain(text) {
  return escapeHtml(text)
    .replace(/\*\*(?=\S)(.+?)(?<=\S)\*\*/g, '<strong>$1</strong>')
    .replace(/__(?=\S)(.+?)(?<=\S)__/g, '<strong>$1</strong>')
    .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)"]+)\)/g, '<a href="$2">$1</a>')
}

// -> { items, ordered, start, sequential, numbers }
//   items      inline-HTML strings, in order, blank lines dropped
//   ordered    every item carried a number
//   start      the first pasted number when ordered, else null
//   sequential the pasted numbers went up by one with no gaps or repeats
export function parseBulkList(text) {
  const lines = String(text || '').split(/\r\n|\r|\n/)
  const items = []
  const numbers = []
  for (const raw of lines) {
    let line = raw.replace(/ /g, ' ').trim()
    // A line that is only a marker ("-", "•", "3.") is an empty item.
    if (!line || /^(?:[-*+–—•◦▪▫■□●○‣⁃·∙]|\(?\d{1,6}[.)])$/.test(line)) continue
    let number = null
    const numbered = NUMBERED.exec(line)
    if (numbered) {
      number = Number(numbered[1])
      line = line.slice(numbered[0].length)
    } else {
      const bullet = SPACED_BULLETS.exec(line) || SYMBOL_BULLETS.exec(line)
      if (bullet) line = line.slice(bullet[0].length)
    }
    line = line.replace(TASK_BOX, '').trim()
    if (!line) continue
    items.push(inlineFromPlain(line))
    numbers.push(number)
  }
  const ordered = items.length > 0 && numbers.every((n) => n !== null)
  const sequential = ordered && numbers.every((n, i) => i === 0 || n === numbers[i - 1] + 1)
  return { items, ordered, start: ordered ? numbers[0] : null, sequential, numbers }
}

const hasText = (item) => typeof item === 'string' && item.replace(/<[^>]*>/g, '').replace(/&nbsp;| /g, ' ').trim() !== ''

// The block after applying a parsed paste. `mode` is "append" or "replace".
// The numbering mode only changes when the editor asked for it:
// `numbered` switches a bulleted list to Numbered (new numbered lists
// continue by default, like the style buttons), `keepStart` starts this
// list at the pasted first number.
export function applyBulkList(block, parsed, { mode = 'append', numbered = false, keepStart = false } = {}) {
  const existing = (Array.isArray(block.items) ? block.items : []).filter(hasText)
  const items = mode === 'replace' ? [...parsed.items] : [...existing, ...parsed.items]
  let next = { ...block, items: items.length ? items : [''] }
  if (numbered && next.style !== 'number') next = { ...next, style: 'number', numberingMode: next.numberingMode || 'continue' }
  if (keepStart && parsed.start && next.style === 'number') next = { ...next, numberingMode: 'custom', startNumber: parsed.start }
  return next
}

export function existingItemCount(block) {
  return (Array.isArray(block.items) ? block.items : []).filter(hasText).length
}
