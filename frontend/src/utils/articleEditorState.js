// Platform hardening (Batch B): what counts as an unsaved change in the
// Article editor. Workflow state (status, schedule, approval) is changed only
// by the workflow actions, never by typing, so it is left out of the
// comparison and is never taken from a recovered browser draft.
export const ARTICLE_WORKFLOW_FIELDS = ['status', 'scheduledAt', 'approvedAt', 'approvedByName']

export function articleComparable(form) {
  if (!form) return form
  const rest = { ...form }
  for (const field of ARTICLE_WORKFLOW_FIELDS) delete rest[field]
  return rest
}

// A recovered draft's content on top of the article's current workflow state.
export function restoreArticleDraft(draftForm, currentForm) {
  const merged = { ...currentForm, ...articleComparable(draftForm) }
  for (const field of ARTICLE_WORKFLOW_FIELDS) merged[field] = currentForm?.[field] ?? null
  return merged
}
