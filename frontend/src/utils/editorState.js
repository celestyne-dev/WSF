// Platform hardening (Batch A): reliable "unsaved changes" detection for
// Studio editors. Forms hold nested arrays/objects (content blocks, media
// references), so equality is structural, not by reference.

// Key order never matters; `undefined` is treated as absent (JSON.stringify
// drops it), so a field that is missing and one that is undefined compare
// equal. Arrays keep their order: reordering blocks IS a change.
export function stableStringify(value) {
  if (value === undefined) return undefined
  if (value === null || typeof value !== 'object') return JSON.stringify(value)
  if (Array.isArray(value)) return `[${value.map((v) => stableStringify(v) ?? 'null').join(',')}]`
  const keys = Object.keys(value).filter((k) => value[k] !== undefined).sort()
  return `{${keys.map((k) => `${JSON.stringify(k)}:${stableStringify(value[k])}`).join(',')}}`
}

export function sameContent(a, b) {
  return stableStringify(a) === stableStringify(b)
}

// Saved / unsaved / saving / failed / conflict, for the status line.
export const SAVE_STATES = {
  saved: 'All changes saved',
  dirty: 'Unsaved changes',
  saving: 'Saving…',
  failed: 'Save failed: your changes are still here, not saved',
  conflict: 'Newer changes exist on the server',
  recovered: 'Unsaved draft recovered: review it, then save',
}

export function wordCountOfBlocks(blocks) {
  let words = 0
  const add = (text) => {
    if (typeof text !== 'string') return
    const plain = text.replace(/<[^>]*>/g, ' ').replace(/&[a-z#0-9]+;/gi, ' ')
    words += (plain.match(/\S+/g) || []).length
  }
  for (const block of blocks || []) {
    if (!block || typeof block !== 'object') continue
    for (const key of ['text', 'title', 'caption', 'quote', 'attribution', 'heading', 'body']) add(block[key])
    for (const item of Array.isArray(block.items) ? block.items : []) add(typeof item === 'string' ? item : item?.text)
  }
  return words
}
