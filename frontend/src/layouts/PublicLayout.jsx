import { lazy, Suspense, useEffect } from 'react'
import { Outlet, useLocation } from 'react-router-dom'
import { useDispatch, useSelector } from 'react-redux'
import Header from '../components/layout/Header'
import Footer from '../components/layout/Footer'
import SearchOverlay from '../components/layout/SearchOverlay'
import { loadNavigation, loadCountries, loadSiteSettings, loadFooter } from '../features/site/siteSlice'
import { closeOverlays } from '../features/navigation/uiSlice'
import { captureAcquisitionContext } from '../utils/analytics'
import { onConsentChange } from '../utils/consent'
import CookieConsent from '../components/consent/CookieConsent'
import TrackingManager from '../components/consent/TrackingManager'
import AdConsentManager from '../components/consent/AdConsentManager'
import AdSessionSync from '../components/ads/AdSessionSync'
import ReferralNotice from '../components/referral/ReferralNotice'
import useSiteStructuredData from '../hooks/useSiteStructuredData'
import { applyCornerStyle } from '../utils/appearance'

// Only needed once a visitor opens the menu (below lg), so it is split out
// of the main bundle; the tap that opens it starts the (small) download.
const MobileNav = lazy(() => import('../components/layout/MobileNav'))
// The newsletter popup only ever appears after a delay or on scroll, so its
// code is fetched after first paint instead of shipping in the main bundle.
const NewsletterPopup = lazy(() => import('../components/newsletter/NewsletterPopup'))

export default function PublicLayout() {
  const dispatch = useDispatch()
  const navigationStatus = useSelector((s) => s.site.navigationStatus)
  const countriesStatus = useSelector((s) => s.site.countriesStatus)
  const settingsStatus = useSelector((s) => s.site.settingsStatus)
  const footerStatus = useSelector((s) => s.site.footerStatus)
  const mobileNavOpen = useSelector((s) => s.ui.mobileNavOpen)
  const cornerStyle = useSelector((s) => s.site.settings?.appearance?.cornerStyle)
  const location = useLocation()

  useSiteStructuredData()

  // Keeps <html data-wsf-corners> in step with the loaded public settings.
  // The server already set it for first paint; until settings arrive
  // (cornerStyle undefined) the server's value is left alone.
  useEffect(() => {
    if (cornerStyle) applyCornerStyle(cornerStyle)
  }, [cornerStyle])

  useEffect(() => {
    if (navigationStatus === 'idle') dispatch(loadNavigation())
    if (countriesStatus === 'idle') dispatch(loadCountries())
    if (settingsStatus === 'idle') dispatch(loadSiteSettings())
    if (footerStatus === 'idle') dispatch(loadFooter())
  }, [navigationStatus, countriesStatus, settingsStatus, footerStatus, dispatch])

  // Acquisition is recorded only with analytics consent (utils/analytics):
  // when consent is given on this page, record the current visit too.
  useEffect(() => onConsentChange((snap) => snap.analytics && captureAcquisitionContext()), [])

  useEffect(() => {
    dispatch(closeOverlays())
    // A #fragment (/privacy#cookies) is the page's own scroll target: the
    // page scrolls to it (LegalPageLayout, ArticlePage). Resetting here
    // would undo that when the content renders on the first commit (the
    // server bootstrap), since this parent effect runs after the page's.
    if (!window.location.hash) window.scrollTo(0, 0)
    captureAcquisitionContext()
  }, [location.pathname, location.search, dispatch])

  return (
    <div className="flex min-h-screen flex-col">
      <Header />
      <ReferralNotice />
      {mobileNavOpen && (
        <Suspense fallback={null}>
          <MobileNav />
        </Suspense>
      )}
      <SearchOverlay />
      <main className="flex-1">
        <Outlet />
      </main>
      <Footer />
      <Suspense fallback={null}>
        <NewsletterPopup />
      </Suspense>
      <CookieConsent />
      <TrackingManager />
      <AdConsentManager />
      <AdSessionSync />
    </div>
  )
}
