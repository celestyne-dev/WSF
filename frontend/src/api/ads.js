import { apiClient, USE_MOCK } from './client'
import { TAB_CHANNEL, createAdEligibilityStore, createAdTabSync } from '../utils/adEligibility'
import { createAdStatusStore } from '../utils/adStatus'

// AdSense Phase 3: the viewer-specific advertising decision for one page
// (backend GET /api/v1/ads/eligibility; private, never cached by a shared
// cache). The request carries the signed-in viewer's access token like any
// other API call; an expired token answers 401 and the API client's usual
// silent refresh retries it once. `suppressAuthRedirect`: a failed refresh
// signs this tab out quietly instead of sending the reader to /login.
export async function fetchAdEligibility({ kind, slug }) {
  if (USE_MOCK) return { eligible: false, reason: 'advertising_off' }
  const { data } = await apiClient.get('/ads/eligibility', { params: { kind, slug }, suppressAuthRedirect: true })
  adStatusStore.seed(data)
  return data
}

// Phase 5 follow-up: the site-wide switch only (GET /api/v1/ads/status).
// Plain fetch, no credentials and no token: the answer is the same for
// everyone and nothing identifies the visitor. Anything but a well-formed
// 2xx answer throws, which the store treats as "off".
export async function fetchAdStatus() {
  if (USE_MOCK) return { active: false }
  const res = await fetch(`${apiClient.defaults.baseURL}/ads/status`, {
    credentials: 'omit',
    cache: 'no-store',
    headers: { Accept: 'application/json' },
  })
  if (!res.ok) throw new Error(`status ${res.status}`)
  const body = await res.json()
  return body?.data
}

export const adStatusStore = createAdStatusStore({ fetcher: fetchAdStatus })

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
