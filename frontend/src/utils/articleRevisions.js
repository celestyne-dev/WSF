// Platform hardening Batch B4: turn an article revision into editor fields.
// Only the writing is restored: title, subtitle, standfirst, body, sources,
// hero image and SEO. Never the slug, status, schedule, approval, byline,
// taxonomy, sponsorship or AI disclosure (workflow and editorial decisions).
// Images deleted since that version are left empty (and reported).
export const ARTICLE_RESTORABLE_FIELDS = [
  ['title', 'Title'], ['subtitle', 'Subtitle'], ['excerpt', 'Excerpt'], ['content', 'Body'], ['sources', 'Sources'],
  ['heroMedia', 'Hero image'], ['seoTitle', 'SEO title'], ['seoDescription', 'SEO description'],
  ['seoCanonical', 'Canonical URL'], ['seoOgMedia', 'Social image'],
]

const mediaId = (m) => (m && m.id) || null

export function restorableArticleValues(form) {
  const out = {}
  for (const [key] of ARTICLE_RESTORABLE_FIELDS) {
    out[key] = key === 'heroMedia' || key === 'seoOgMedia' ? mediaId(form?.[key]) : form?.[key] ?? null
  }
  return out
}

export function revisionToArticleForm(revisionForm, missingMedia, currentForm) {
  const missingBlocks = new Set(missingMedia?.blocks || [])
  const next = { ...currentForm }
  for (const [key] of ARTICLE_RESTORABLE_FIELDS) next[key] = revisionForm[key]
  next.content = (revisionForm.content || []).map((block, i) => (missingBlocks.has(i) ? { ...block, media: null } : block))
  if (missingMedia?.hero) next.heroMedia = null
  if (missingMedia?.ogImage) next.seoOgMedia = null
  return next
}
