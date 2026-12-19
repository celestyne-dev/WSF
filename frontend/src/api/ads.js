import { apiClient, USE_MOCK } from './client'
import { TAB_CHANNEL, createAdEligibilityStore, createAdTabSync } from '../utils/adEligibility'

// AdSense Phase 3: the viewer-specific advertising decision for one page
// (backend GET /api/v1/ads/eligibility; private, never cached by a shared
// cache). The request carries the signed-in viewer's access token like any
// other API call; an expired token answers 401 and the API client's usual
// silent refresh retries it once. `suppressAuthRedirect`: a failed refresh
// signs this tab out quietly instead of sending the reader to /login.
export async function fetchAdEligibility({ kind, slug }) {
  if (USE_MOCK) return { eligible: false, reason: 'advertising_off' }
  const { data } = await apiClient.get('/ads/eligibility', { params: { kind, slug }, suppressAuthRedirect: true })
  return data
}

export const adEligibilityStore = createAdEligibilityStore({ fetcher: fetchAdEligibility })

function openChannel() {
  try {
    return typeof BroadcastChannel === 'function' ? new BroadcastChannel(TAB_CHANNEL) : null
  } catch {
    return null
  }
}

let tabSync = null
/** Created on first use (only while advertising is switched on). */
export function adTabSync() {
  if (!tabSync) tabSync = createAdTabSync({ store: adEligibilityStore, channel: openChannel() })
  return tabSync
}

/** A membership change this tab knows about (payment confirmed, membership
 * page shows a different state): drop cached answers here and in other
 * tabs. Cheap and safe to call when advertising is off. */
export function notifyAdViewerChanged() {
  if (tabSync) tabSync.announce('membership-changed')
  else adEligibilityStore.invalidate()
}
