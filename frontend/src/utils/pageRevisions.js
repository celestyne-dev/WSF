// Platform hardening (Batch B): turn a page revision into editor fields.
// Never restores the slug, status or review record; images deleted since
// that version are left empty (and reported) instead of breaking the save.
export function revisionToForm(data, missingMedia, currentForm) {
  const missingBlocks = new Set(missingMedia?.blocks || [])
  const content = (data.content || []).map((block, i) => (missingBlocks.has(i) ? { ...block, media: null } : block))
  return {
    ...currentForm,
    title: data.title || '',
    internalName: data.internal_name || '',
    subtitle: data.subtitle || '',
    content,
    heroMedia: data.hero_media_id && !missingMedia?.hero ? { id: data.hero_media_id } : null,
    effectiveDate: data.effective_date || '',
    seoTitle: data.seo?.title || '',
    seoDescription: data.seo?.description || '',
    seoCanonical: data.seo?.canonical || '',
    seoOgMedia: data.seo?.ogImageMediaId && !missingMedia?.ogImage ? { id: data.seo.ogImageMediaId } : null,
  }
}
