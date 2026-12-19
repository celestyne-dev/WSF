import { useEffect, useRef } from 'react'
import { useSelector } from 'react-redux'
import { adTabSync } from '../../api/ads'
import { viewerKey } from '../../utils/adEligibility'

// AdSense Phase 3: tells this browser's other tabs when this tab signs in
// or out, so their cached advertising answers are dropped (and an anonymous
// tab shows no advertising once another tab has signed in). Mounted once in
// PublicLayout; does nothing while advertising is switched off.
export default function AdSessionSync() {
  const active = useSelector((s) => Boolean(s.site.settings?.advertising?.active))
  const sessionChecked = useSelector((s) => s.auth.sessionChecked)
  const viewer = viewerKey(useSelector((s) => s.auth.user?.id ?? null))
  const last = useRef(null)

  useEffect(() => {
    if (!active || !sessionChecked) return
    const previous = last.current
    last.current = viewer
    // The first value after load is this tab's restored session, not a change.
    if (previous === null || previous === viewer) return
    adTabSync().announce(viewer === 'anon' ? 'signed-out' : 'signed-in')
  }, [active, sessionChecked, viewer])

  return null
}
