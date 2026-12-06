// Hardening Batch C4: long-form policy pages (70-110+ blocks).
// Pure helpers so the layout and its tests share one definition.
import { buildHeadingToc } from './headingToc.js'

// Every heading gets a stable, unique anchor (headingToc.js). The contents
// list shows H2 and H3 only, so a 100-block policy stays scannable; H4
// headings keep their anchors for deep links.
export const LEGAL_TOC_LEVELS = [2, 3]

export function buildLegalToc(blocks) {
  const all = buildHeadingToc(blocks)
  return {
    // Keyed by block index: an empty heading block (no text, no anchor)
    // never shifts the anchors of the headings after it.
    idByIndex: new Map(all.map((h) => [h.index, h.id])),
    entries: all.filter((h) => LEGAL_TOC_LEVELS.includes(h.level)),
    sectionIds: all.filter((h) => h.level === 2).map((h) => h.id),
  }
}

// The public date lines. Effective date is the editor-set legal date;
// Last reviewed is the date someone confirmed the saved page. Each appears
// only when it is set; neither is ever invented from a save timestamp.
export function legalDateLines({ effectiveDate, lastReviewedOn } = {}) {
  const lines = []
  if (effectiveDate) lines.push({ key: 'effective', label: 'Effective date', value: effectiveDate })
  if (lastReviewedOn) lines.push({ key: 'reviewed', label: 'Last reviewed', value: lastReviewedOn })
  return lines
}

// A general page is laid out as a policy document (contents list, dates, no
// hero image) when the editor gives it an effective date. Nothing else
// changes for ordinary general pages.
export function isPolicyDocument(page) {
  return !!page && (page.pageType !== 'general' || !!page.effectiveDate)
}

// Which heading id is "current" for the contents list: the last one whose
// top has scrolled above the reading line.
// 120px: just below the sticky header (headings use scroll-mt-28 = 112px).
export function currentSectionId(positions, readingLine = 120) {
  let current = null
  for (const { id, top } of positions) {
    if (top - readingLine <= 0) current = id
    else break
  }
  return current || (positions[0] ? positions[0].id : null)
}
