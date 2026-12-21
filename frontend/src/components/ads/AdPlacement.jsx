import { useEffect, useRef, useState, useSyncExternalStore } from 'react'
import { useSelector } from 'react-redux'
import useAdEligibility from '../../hooks/useAdEligibility'
import { consentSnapshot, onConsentChange } from '../../utils/consent'
import { googleCmp } from '../../utils/adConsent'
import { adConsentGate, viewerKey } from '../../utils/adEligibility'
import { adsenseLoader, resolveAdRender, SITE_OFF_REASONS } from '../../utils/adsense'
import { statusAllows } from '../../utils/adStatus'
import { adStatusStore } from '../../api/ads'
import { hasCmsAccess } from '../../utils/permissions'

// AdSense Phase 4: one advertisement placement. Every rule from Phase 3
// still decides WHETHER it renders: the server's decision for this page and
// viewer (useAdEligibility: site and emergency switches, page, sponsored /
// editor exclusion, substance, Circle membership, purchases) and the
// visitor's consent (adConsentGate). utils/adsense.js decides HOW: a
// simulated unit in test mode (no Google request of any kind), Google's
// official ad code in live mode. Nothing renders, not even an empty box,
// until every answer is in, so an ad never flashes for a Circle member
// while their session is being restored.

// Simulated units: Studio staff on the real site, and everyone in a local
// development or browser-test build. Never part of a production build's
// public experience.
const SIMULATE_FOR_ALL = import.meta.env.DEV || import.meta.env.VITE_AD_SIMULATION === 'all'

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
  return [c.decided, c.gpc, c.marketing, cmp?.failed, cmp?.gdprApplies, cmp?.usPrivacy].join('|')
}

const noRuntime = () => () => {}
const idleSnapshot = { status: 'idle', halted: false }

export default function AdPlacement({ kind, slug, slot, className = '' }) {
  const decision = useAdEligibility(kind, slug)
  const config = useSelector((s) => s.site.settings?.advertising)
  const cmpConfigured = useSelector((s) => Boolean(s.site.settings?.adConsent))
  const user = useSelector((s) => s.auth.user)
  useSyncExternalStore(subscribe, consentKey, () => '')
  const loader = config?.active ? adsenseLoader() : null
  const runtime = useSyncExternalStore(loader ? loader.subscribe : noRuntime, loader ? loader.getSnapshot : () => idleSnapshot)
  const [unfilledKey, setUnfilledKey] = useState(null)
  // Phase 5 follow-up: the open-page switch check (utils/adStatus.js).
  const status = useSyncExternalStore(adStatusStore.subscribe, adStatusStore.getSnapshot)
  const [admitted, setAdmitted] = useState(null)

  const consent = consentSnapshot()
  const gate = adConsentGate({
    consent,
    cmp: { configured: cmpConfigured, failed: googleCmp?.failed, gdprApplies: googleCmp?.gdprApplies, usPrivacy: googleCmp?.usPrivacy },
  })
  const preview = SIMULATE_FOR_ALL || hasCmsAccess(user)
  const siteStatus = statusAllows(status, admitted) ? 'on' : status.state === 'off' ? 'off' : 'pending'
  const result = resolveAdRender({ config, decision, gate, slot, preview, runtime, siteStatus })
  // Rendered under this status: a merely stale "on" keeps it on screen (an
  // answer is on its way); a NEW unit needs a fresh "on". Any "off" ends it.
  if (result.render && admitted !== status.offGen) setAdmitted(status.offGen)

  // Keep the status current only while this placement is ready to show an
  // ad (eligible and consented): no status requests otherwise.
  const wantsAd = Boolean(config?.active) && decision.eligible === true && gate.allowed
  useEffect(() => (wantsAd ? adStatusStore.watch() : undefined), [wantsAd])

  // Advertising switched off (or the emergency switch, seen by the
  // eligibility answer or the open-page status check, or a failed status
  // check) after Google's script started, or consent no longer positive (Marketing withdrawn, GPC, a US
  // opt-out through Google's link, Google's tag re-processing its signals or
  // failing): no further ad request in this page view, so a unit is never
  // re-requested after a transient change.
  const siteOff = SITE_OFF_REASONS.includes(decision.reason) || status.state === 'off'
  const consentGone = !gate.allowed
  useEffect(() => {
    if (!loader || runtime.status === 'idle') return
    if (siteOff || consentGone || result.reason === 'personalisation_changed') loader.halt()
  }, [loader, runtime.status, siteOff, consentGone, result.reason])

  if (!result.render) return null
  const unitKey = `${slug}:${slot}:${viewerKey(user?.id ?? null)}`
  return (
    <aside
      hidden={unfilledKey === unitKey}
      aria-label="Advertisement"
      className={`wsf-ad wsf-ad--${slot} ${className}`}
      data-wsf-ad-slot={slot}
      data-wsf-ad-mode={result.mode}
    >
      <p className="wsf-ad__label">Advertisement</p>
      {result.mode === 'simulated' ? (
        <SimulatedUnit slot={slot} />
      ) : (
        <AdsenseUnit key={unitKey} loader={loader} publisherId={config.publisherId} unitId={result.unitId} npa={result.npa} onUnfilled={() => setUnfilledKey(unitKey)} />
      )}
    </aside>
  )
}

function SimulatedUnit({ slot }) {
  return (
    <div className="wsf-ad__frame wsf-ad__sim" data-wsf-ad-simulated="true">
      <span>Simulated advertisement</span>
      <span className="wsf-ad__sim-note">Test mode · {slot} · no request sent to Google</span>
    </div>
  )
}

// Google's ad code, unchanged apart from data-full-width-responsive="false"
// (a documented option) so the unit stays inside the reading column. A fresh
// <ins> per article, slot and viewer; requested once on mount, never again.
function AdsenseUnit({ loader, publisherId, unitId, npa, onUnfilled }) {
  const ref = useRef(null)
  const unfilledRef = useRef(onUnfilled)
  useEffect(() => {
    unfilledRef.current = onUnfilled
  })

  useEffect(() => {
    const ins = ref.current
    if (!ins) return undefined
    loader.load(publisherId)
    loader.push(ins, { npa })
    // Google marks a unit it could not fill: collapse the whole placement
    // (label included) instead of leaving an empty reserved box.
    const watch = new MutationObserver(() => {
      if (ins.getAttribute('data-ad-status') === 'unfilled') unfilledRef.current?.()
    })
    watch.observe(ins, { attributes: true, attributeFilter: ['data-ad-status'] })
    return () => watch.disconnect()
    // One request per mounted unit: deliberately not re-run when npa changes
    // (a change halts advertising instead, see AdPlacement).
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [loader, publisherId, unitId])

  return (
    <div className="wsf-ad__frame">
      <ins
        ref={ref}
        className="adsbygoogle"
        style={{ display: 'block' }}
        data-ad-client={publisherId}
        data-ad-slot={unitId}
        data-ad-format="auto"
        data-full-width-responsive="false"
      />
    </div>
  )
}
