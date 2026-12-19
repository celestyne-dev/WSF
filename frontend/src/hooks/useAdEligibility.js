import { useEffect, useSyncExternalStore } from 'react'
import { useSelector } from 'react-redux'
import { useLocation } from 'react-router-dom'
import { adEligibilityStore, adTabSync } from '../api/ads'
import { isAdSafeLocation, resolveAdDecision, viewerKey } from '../utils/adEligibility'

// AdSense Phase 3: the server's advertising decision for one page and the
// current viewer ({eligible, reason}). Asks only while advertising is
// switched on, only after the session has been restored (so an active
// Circle member never sees an ad before their status is known), at most
// once per viewer and page per minute, and again when the tab returns to
// the foreground. Silent token refresh keeps the same viewer: no new
// request. Signing in or out changes the viewer: a new request, nothing
// shown until it answers.
export default function useAdEligibility(kind, slug) {
  const location = useLocation()
  const advertising = useSelector((s) => s.site.settings?.advertising)
  const sessionChecked = useSelector((s) => s.auth.sessionChecked)
  const userId = useSelector((s) => s.auth.user?.id ?? null)
  const active = Boolean(advertising?.active)
  const viewer = viewerKey(userId)
  const safeLocation = isAdSafeLocation(location)
  const ready = active && sessionChecked && safeLocation && Boolean(kind) && Boolean(slug)
  const key = adEligibilityStore.keyOf({ viewer, kind, slug })
  const entry = useSyncExternalStore(adEligibilityStore.subscribe, () => adEligibilityStore.get(key))
  const sync = active ? adTabSync() : null

  useEffect(() => {
    if (!ready) return undefined
    sync?.ownSessionChanged(viewer)
    adEligibilityStore.request({ viewer, kind, slug })
    const onVisible = () => {
      if (document.visibilityState === 'visible') adEligibilityStore.request({ viewer, kind, slug })
    }
    document.addEventListener('visibilitychange', onVisible)
    return () => document.removeEventListener('visibilitychange', onVisible)
  }, [ready, viewer, kind, slug, sync])

  return resolveAdDecision({ active, sessionChecked, safeLocation, viewer, foreignSignIn: sync?.foreignSignIn, entry })
}
