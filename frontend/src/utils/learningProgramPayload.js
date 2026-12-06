// The ONE place the course editor's form becomes the API payload. The
// editor passes its form state here unchanged (never a pre-built payload):
// mapping twice dropped the cover and the final assessment on every save.
// Images and the assessment are always sent explicitly — `heroMediaId:
// null` removes the cover, `finalAssessment: []` removes the questions —
// and the backend keeps whatever a request leaves out.
export function programFormToPayload(form) {
  const accessType = form.accessType || 'free'
  const trimmed = (value) => (typeof value === 'string' ? value.trim() || null : value ?? null)
  return {
    title: form.title,
    slug: form.slug || undefined,
    subtitle: form.subtitle || undefined,
    shortDescription: form.shortDescription || undefined,
    programType: form.programType || 'course',
    difficultyLevel: form.difficultyLevel || undefined,
    audience: form.audience || [],
    topicSlugs: form.topicSlugs || [],
    overview: form.overview || [],
    // Blank lines typed in the editor are ignored (never sent).
    learningOutcomes: (form.learningOutcomes || []).map((s) => (typeof s === 'string' ? s.trim() : '')).filter(Boolean),
    skills: (form.skills || []).map((s) => (typeof s === 'string' ? s.trim() : '')).filter(Boolean),
    lifetimeAccess: form.lifetimeAccess || 'default',
    finalAssessment: form.finalAssessmentQuestions || [],
    finalAssessmentRequired: !!form.finalAssessmentRequired,
    finalAssessmentPassingScore: Number(form.finalAssessmentPassingScore) || 70,
    // Phase 6: sent only when loaded/edited, so older forms never reset it.
    ...(form.finalAssessmentSettings !== undefined ? { finalAssessmentSettings: form.finalAssessmentSettings } : {}),
    // Phase 7: rules and lesson order (omitted by older forms = keep).
    ...(form.completionRules !== undefined ? { completionRules: form.completionRules } : {}),
    ...(form.completionRulesApplyTo ? { completionRulesApplyTo: form.completionRulesApplyTo } : {}),
    ...(form.sequentialUnlock ? { sequentialUnlock: form.sequentialUnlock } : {}),
    prerequisites: (form.prerequisites || []).map((s) => (typeof s === 'string' ? s.trim() : '')).filter(Boolean),
    durationValue: form.durationValue === '' || form.durationValue == null ? undefined : Number(form.durationValue),
    durationUnit: form.durationUnit || undefined,
    heroMediaId: form.heroMedia?.id ?? null,
    primaryInstructorSlug: form.primaryInstructorSlug || undefined,
    coInstructorSlugs: form.coInstructorSlugs || [],
    providerOrganizationSlug: form.providerOrganizationSlug || undefined,
    deliveryMode: form.deliveryMode || 'self_paced',
    // Descriptive format; '' (Automatic) is sent as null = derived from the lessons.
    primaryFormat: form.primaryFormat || null,
    eventSlugs: form.eventSlugs || [],
    accessType,
    // Free courses only: registration required (the default for new courses) or public.
    registrationRequired: accessType === 'free' ? form.registrationRequired !== false : false,
    productSlug: accessType === 'product' ? form.productSlug || undefined : undefined,
    checkoutMode: accessType === 'product' ? form.checkoutMode || 'account' : 'account',
    externalUrl: accessType === 'external' ? form.externalUrl || undefined : undefined,
    certificateEnabled: !!form.certificateEnabled,
    certificateTitle: trimmed(form.certificateTitle),
    certificateSignatoryName: trimmed(form.certificateSignatoryName),
    certificateSignatoryTitle: trimmed(form.certificateSignatoryTitle),
    relatedArticleSlugs: form.relatedArticleSlugs || [],
    relatedResourceSlugs: form.relatedResourceSlugs || [],
    featured: !!form.featured,
    status: form.status || 'draft',
    seo: {
      title: form.seoTitle || undefined,
      description: form.seoDescription || undefined,
      canonical: form.seoCanonical || undefined,
      ogImageMediaId: form.seoOgMedia?.id || undefined,
    },
  }
}
