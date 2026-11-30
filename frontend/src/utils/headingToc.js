// Heading anchors for "On this page" / "In this article" navigation.
// Ids are derived purely from each heading block's own text (never a
// separate CMS field, never an API call), so renaming a heading just
// works. Duplicates get a stable "-2", "-3", ... suffix in document order.
// Shared by LegalPage and ArticlePage.
export function slugifyHeading(text) {
  const base = (text || '')
    .toLowerCase()
    .replace(/[^a-z0-9\s-]/g, '')
    .trim()
    .replace(/\s+/g, '-')
    .slice(0, 60)
  return base || 'section'
}

// Every id is unique, even when a suffixed id collides with another
// heading's own slug ("Early life", "Early life", "Early life 2" used to give
// two "early-life-2" anchors and a TOC entry that jumped to the wrong
// heading). Mirrored by article_heading_ids in backend first_paint.py.
// Intentionally repeated headings all stay, each with its own anchor.
export function uniqueHeadingIds(texts) {
  const used = new Set()
  return texts.map((text) => {
    const base = slugifyHeading(text)
    let id = base
    for (let n = 2; used.has(id); n += 1) id = `${base}-${n}`
    used.add(id)
    return id
  })
}

export function buildHeadingToc(blocks) {
  const list = (Array.isArray(blocks) ? blocks : [])
    .map((block, index) => ({ block, index }))
    .filter(({ block }) => block && block.type === 'heading' && (block.text || '').trim())
  const ids = uniqueHeadingIds(list.map(({ block }) => block.text))
  return list.map(({ block, index }, i) => ({ id: ids[i], text: block.text, level: block.level || 2, index }))
}

// Article "In this article": H2/H3 only, shown only from three headings up
// (a short piece doesn't need navigation). Every heading still gets its id.
export const ARTICLE_TOC_MIN_HEADINGS = 3

export function buildArticleToc(blocks) {
  const all = buildHeadingToc(blocks)
  const entries = all.filter((h) => h.level === 2 || h.level === 3)
  return {
    idByIndex: new Map(all.map((h) => [h.index, h.id])),
    entries: entries.length >= ARTICLE_TOC_MIN_HEADINGS ? entries : [],
  }
}
