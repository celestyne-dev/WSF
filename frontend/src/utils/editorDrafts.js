// Platform hardening (Batch A/B): browser-side safety copy of an editor's
// UNSAVED work, so a refresh, the browser's Back button, a session expiry
// redirect or a closed-by-mistake route doesn't lose hours of writing.
//
// Privacy choices:
//   * sessionStorage, not localStorage: the copy belongs to this browser tab
//     and is deleted by the browser when the tab's session ends (it survives
//     reloads and, in most browsers, crash restore). Unpublished policies or
//     articles are not left on a shared computer indefinitely.
//   * Scoped to the signed-in staff account and to one record
//     (wsf-editor-draft:<user>:<type>:<id|new>): another account using the
//     same tab never sees it, and a copy is never offered for another record.
//   * Only the editable form is stored: never tokens, passwords or anything
//     from the auth state. Copies older than DRAFT_TTL_MS are discarded.
//   * Every storage call is guarded: a full or blocked storage never breaks
//     editing (the editor just reports that no safety copy could be kept).
export const DRAFT_STORAGE_KEY = 'wsf-editor-draft'
export const DRAFT_TTL_MS = 7 * 24 * 60 * 60 * 1000

function storage() {
  try {
    return typeof window !== 'undefined' ? window.sessionStorage : null
  } catch {
    return null
  }
}

export function draftKey(userId, type, recordId) {
  if (!userId || !type) return null
  return `${DRAFT_STORAGE_KEY}:${userId}:${type}:${recordId || 'new'}`
}

// -> true when stored, false when storage is unavailable or full.
export function saveDraft(key, form, baseVersion) {
  const s = storage()
  if (!s || !key) return false
  try {
    s.setItem(key, JSON.stringify({ v: 1, savedAt: Date.now(), baseVersion: baseVersion || null, form }))
    return true
  } catch {
    return false
  }
}

export function loadDraft(key, now = Date.now()) {
  const s = storage()
  if (!s || !key) return null
  try {
    const raw = s.getItem(key)
    if (!raw) return null
    const data = JSON.parse(raw)
    if (!data || data.v !== 1 || typeof data.form !== 'object' || now - (data.savedAt || 0) > DRAFT_TTL_MS) {
      s.removeItem(key)
      return null
    }
    return data
  } catch {
    return null
  }
}

export function clearDraft(key) {
  const s = storage()
  if (!s || !key) return
  try {
    s.removeItem(key)
  } catch {
    // nothing else to do
  }
}
