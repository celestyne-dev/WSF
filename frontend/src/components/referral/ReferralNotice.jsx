import { useEffect, useRef, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { checkReferral, recordReferralVisit } from '../../api/affiliates'
import { hasConsent } from '../../utils/consent'
import { captureFromSearch, clearReferral, currentReferral, onReferralChange } from '../../utils/referral'

// Batch D6a: picks up `?ref=CODE`, tells the visitor they arrived through a
// referral link (with the disclosure text staff approved, nothing composed
// here), and lets them remove it. The aggregate visit count is sent only
// with analytics consent. Nothing is shown when the programme is off or the
// code isn't valid.
export default function ReferralNotice() {
  const location = useLocation()
  const [info, setInfo] = useState(null)
  const counted = useRef(new Set())

  useEffect(() => {
    const fresh = captureFromSearch(location.search)
    const referral = currentReferral()
    // A cleared referral is handled by the onReferralChange listener below.
    if (!referral) return undefined
    let live = true
    checkReferral(referral.code).then((result) => {
      if (!live) return
      if (!result?.valid) {
        if (referral.source === 'link') clearReferral()
        setInfo(null)
        return
      }
      setInfo(result)
      if (fresh && hasConsent('analytics') && !counted.current.has(fresh)) {
        counted.current.add(fresh)
        recordReferralVisit(fresh).catch(() => {})
      }
    }).catch(() => {})
    return () => { live = false }
  }, [location.search])

  useEffect(() => onReferralChange((ref) => { if (!ref) setInfo(null) }), [])

  if (!info) return null
  return (
    <aside className="border-b border-taupe-200 bg-cream-50 px-4 py-2 text-sm text-charcoal-700" data-testid="referral-notice">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-3 gap-y-1">
        <span>You arrived through a referral link from <strong>{info.affiliateName}</strong>.</span>
        {info.disclosure && <span className="text-charcoal-600">{info.disclosure}</span>}
        <button type="button" onClick={() => { clearReferral(); setInfo(null) }}
          className="ml-auto text-xs font-semibold text-burgundy-600 hover:underline">
          Remove referral
        </button>
      </div>
    </aside>
  )
}
