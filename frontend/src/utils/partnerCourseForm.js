// Batch D3b: the partner course editor's form -> partner API payload.
// Only the keys the partner portal accepts (backend partner_content.DETAIL_KEYS);
// commercial and publishing settings are never sent from a partner screen
// (the server refuses them anyway).
const lines = (list) => (list || []).map((s) => (typeof s === 'string' ? s.trim() : '')).filter(Boolean)

export function partnerDetailsPayload(form) {
  return {
    title: (form.title || '').trim(),
    subtitle: form.subtitle || null,
    shortDescription: form.shortDescription || null,
    programType: form.programType || 'course',
    difficultyLevel: form.difficultyLevel || null,
    audience: form.audience || [],
    overview: form.overview || [],
    learningOutcomes: lines(form.learningOutcomes),
    skills: lines(form.skills),
    prerequisites: lines(form.prerequisites),
    durationValue: form.durationValue === '' || form.durationValue == null ? null : Number(form.durationValue),
    durationUnit: form.durationUnit || null,
    deliveryMode: form.deliveryMode || 'self_paced',
    heroMediaId: form.heroMedia?.id ?? null,
    // D3c: the final assessment and the proposed completion rules are part
    // of the reviewed course. Rules apply to NEW learners only: moving
    // learners already part-way through stays a WSF decision, so
    // completionRulesApplyTo is never sent from here.
    finalAssessment: form.finalAssessmentQuestions || [],
    finalAssessmentRequired: !!form.finalAssessmentRequired,
    finalAssessmentPassingScore: Number(form.finalAssessmentPassingScore) || 70,
    ...(form.finalAssessmentSettings !== undefined ? { finalAssessmentSettings: form.finalAssessmentSettings } : {}),
    ...(form.completionRules !== undefined ? { completionRules: form.completionRules } : {}),
    sequentialUnlock: form.sequentialUnlock || 'off',
  }
}

export const REVIEW_LABELS = {
  draft: 'Draft',
  submitted: 'Waiting for WSF review',
  changes_requested: 'Changes requested',
  approved: 'Approved, not yet published',
  published: 'Published',
}

export const REVIEW_ACTION_LABELS = {
  created: 'Draft created',
  submitted: 'Submitted for review',
  withdrawn: 'Withdrawn from review',
  changes_requested: 'Changes requested by WSF',
  approved: 'Approved by WSF',
  published: 'Published by WSF',
  reopened: 'Reopened for changes',
}

// A partner may edit only a draft or a course sent back for changes.
export const partnerCanEdit = (reviewStatus) => reviewStatus === 'draft' || reviewStatus === 'changes_requested'

// Integer percentage from the server, or null when the cohort is too small to show.
export const rateLabel = (rate, threshold) => (rate == null ? `Shown from ${threshold} learners` : `${rate}%`)
