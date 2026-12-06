// Platform hardening (Batch A): helpers for "one item per line" fields.
export function cleanLines(lines) {
  return (lines || []).map((s) => (typeof s === 'string' ? s.trim() : '')).filter(Boolean)
}

export function listFieldProblem(lines, { maxItems, maxLength, label }) {
  const items = cleanLines(lines)
  if (maxItems && items.length > maxItems) return `${label}: at most ${maxItems} (you have ${items.length}). Remove or combine ${items.length - maxItems}.`
  const tooLong = maxLength ? items.findIndex((s) => s.length > maxLength) : -1
  if (tooLong >= 0) return `${label}: item ${tooLong + 1} is ${items[tooLong].length} characters; the limit is ${maxLength}.`
  return null
}
