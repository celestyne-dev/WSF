// Platform hardening (Batch A): one clear, accurate message for every way a
// Studio save can fail. The editor keeps the draft in every case; this only
// decides what to tell the editor.
const CAMEL = (key) => key.replace(/_([a-z])/g, (_, c) => c.toUpperCase())

export function describeSaveError(err, what = 'saving') {
  const response = err?.response
  const body = response?.data?.error || {}
  const status = response?.status
  if (!response) {
    return { message: `Couldn't reach WSF while ${what} (network problem or the server is unavailable). Your changes are still here — check your connection and save again.` }
  }
  if (status === 409 && body.code === 'edit_conflict') {
    return { message: body.message, conflict: { currentUpdatedAt: body.details?.currentUpdatedAt || null, updatedBy: body.details?.updatedBy || null } }
  }
  if (status === 401) {
    return { message: 'Your sign-in has expired. Your changes are still here: sign in again in a new tab, come back to this tab and save.' }
  }
  if (status === 403) return { message: body.message || `You don't have permission for ${what}. Your changes are still here.` }
  if (status === 413) return { message: 'This content is larger than the server accepts in one save. Your changes are still here; split very long content or contact the site administrator.' }
  if (status === 429) return { message: 'Too many requests in a short time. Wait a minute, then save again — your changes are still here.' }
  if (status === 422 || status === 400) {
    const details = body.details && typeof body.details === 'object' ? body.details : null
    const fieldErrors = details
      ? Object.fromEntries(Object.entries(details).map(([k, v]) => [CAMEL(k), Array.isArray(v) ? v.join(' ') : String(v)]))
      : null
    return { message: body.message || 'Some fields need attention before saving.', fieldErrors }
  }
  if (status >= 500) return { message: `WSF had a problem ${what} (server error ${status}). Your changes are still here — try again in a moment.` }
  return { message: body.message || `Something went wrong ${what}. Your changes are still here.` }
}
