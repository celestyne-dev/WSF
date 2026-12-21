import { useEffect } from 'react'
import { useLocation } from 'react-router-dom'
import { useSelector } from 'react-redux'
import { consentSnapshot, onConsentChange } from '../../utils/consent'
import { adSignals, consentMessageDocument, googleCmp, INITIAL_DOCUMENT_PATH } from '../../utils/adConsent'

// AdSense Phase 2: connects Google Privacy & messaging (public settings
// `adConsent`, absent unless switched on in Studio) to WSF's own consent
// choices. Renders nothing and does nothing while `adConsent` is absent.
// Never starts Google's tag on checkout, purchase-access or token pages, nor
// after a visit began on one (Phase 5.1: that document's stricter Content
// Security Policy stays in force for the whole visit). The tag is started
// whatever the advertising switch says: consent is collected first.
// Phase 5: the same tag serves Google's US state regulations message; its
// GPP answer (googleCmp.usPrivacy) is part of the Consent Mode signals.
export default function AdConsentManager() {
  const adConsent = useSelector((s) => s.site.settings?.adConsent)
  const { pathname } = useLocation()
  const publisherId = adConsent?.provider === 'google' ? adConsent.publisherId : null

  useEffect(() => {
    if (!googleCmp) return
    googleCmp.configure(publisherId)
    if (publisherId && consentMessageDocument(pathname) && consentMessageDocument(INITIAL_DOCUMENT_PATH)) googleCmp.load()
  }, [publisherId, pathname])

  useEffect(() => {
    if (!googleCmp || !publisherId) return undefined
    const apply = () =>
      googleCmp.applySignals(adSignals({ ...consentSnapshot(), gdprApplies: googleCmp.gdprApplies, usPrivacy: googleCmp.usPrivacy }))
    apply()
    const offConsent = onConsentChange(apply)
    const offCmp = googleCmp.onChange(apply)
    return () => {
      offConsent()
      offCmp()
    }
  }, [publisherId])

  return null
}
