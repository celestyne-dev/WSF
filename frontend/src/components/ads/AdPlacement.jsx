import { useSyncExternalStore } from 'react'
import { useSelector } from 'react-redux'
import useAdEligibility from '../../hooks/useAdEligibility'
import { consentSnapshot, onConsentChange } from '../../utils/consent'
import { googleCmp } from '../../utils/adConsent'
import { adConsentGate } from '../../utils/adEligibility'

// AdSense Phase 3: where an advertisement MAY go, once every rule agrees:
// the server's decision for this page and viewer (useAdEligibility) and the
// visitor's consent (adConsentGate). Phase 3 renders no ad unit, loads no
// script and makes no Google request: an eligible placement is an empty,
// hidden marker only, so eligibility can be verified end to end. Ad units
// arrive in a later, separately approved phase.

function subscribe(fn) {
  const offConsent = onConsentChange(fn)
  const offCmp = googleCmp?.onChange(fn) || (() => {})
  return () => {
    offConsent()
    offCmp()
  }
}

function consentKey() {
  const c = consentSnapshot()
  const cmp = googleCmp
  return [c.decided, c.gpc, c.marketing, cmp?.failed, cmp?.gdprApplies].join('|')
}

export default function AdPlacement({ kind, slug, slot }) {
  const decision = useAdEligibility(kind, slug)
  const cmpConfigured = useSelector((s) => Boolean(s.site.settings?.adConsent))
  useSyncExternalStore(subscribe, consentKey, () => '')
  if (!decision.eligible) return null
  const consent = consentSnapshot()
  const gate = adConsentGate({
    consent,
    cmp: { configured: cmpConfigured, failed: googleCmp?.failed, gdprApplies: googleCmp?.gdprApplies },
  })
  if (!gate.allowed) return null
  return (
    <div
      hidden
      aria-hidden="true"
      data-wsf-ad-slot={slot}
      data-wsf-ad-test-mode={decision.testMode ? 'true' : 'false'}
      data-wsf-ad-personalised={String(gate.personalised)}
    />
  )
}
