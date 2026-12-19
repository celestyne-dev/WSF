import { apiClient, USE_MOCK } from './client'
import { delay } from './mockUtils'
import { mapMediaRef } from '../utils/media'
import { mapAdvertising } from '../utils/adEligibility'

// Each mock dataset here is only needed when VITE_USE_MOCK=true —
// dynamic-imported per module so a real-mode production build never
// fetches any of them.
let _mockNavigation
async function loadMockNavigation() {
  if (!_mockNavigation) _mockNavigation = await import('../mock/navigation')
  return _mockNavigation
}
let _mockHomepageModules
async function loadMockHomepageModules() {
  if (!_mockHomepageModules) _mockHomepageModules = await import('../mock/homepageModules')
  return _mockHomepageModules
}
let _mockAdmin
async function loadMockAdmin() {
  if (!_mockAdmin) _mockAdmin = await import('../mock/admin')
  return _mockAdmin
}

// The public /public/navigation shape (see backend
// services/navigation.py:serialize_public_menu_item) already excludes
// hidden/non-public items and resolves entity-typed items (Topic/Series/
// Page) to a real `url` — the frontend never needs to know an item was a
// "topic" vs a "route" to render it, only whether it's clickable (`url`
// present) or a non-clickable "group" grouping label (`itemType ===
// 'group'`, `url` null).
function mapNavItem(item) {
  return {
    id: item.id,
    label: item.label,
    url: item.url,
    itemType: item.itemType,
    // "internal" | "external" | "group" — resolved server-side (see
    // utils/navigation.js's publicNavLink, which also infers it for older
    // or mock payloads that lack it).
    linkType: item.linkType || null,
    openNewTab: item.openNewTab,
    style: item.style,
    children: (item.children || []).map(mapNavItem),
  }
}

// Footer's own groups/social/branding come from api/footer.js:fetchFooter()
// (GET /public/footer) instead — this only covers primary/secondary
// (header) navigation, plus `social` for MobileNav's social row, which
// reads this same socialLinks list (already visible-filtered server-side).
export function mapNavigation(data) {
  const menus = data.menus || {}
  return {
    primary: (menus.primary?.items || []).map(mapNavItem),
    secondary: (menus.secondary?.items || []).map(mapNavItem),
    social: (data.socialLinks || []).map((s) => ({ platform: s.platform, url: s.url, handle: s.handle })),
  }
}

export function mapHomepageModule(m) {
  return {
    id: m.id,
    type: m.type,
    enabled: m.enabled,
    order: m.sort_order,
    heading: m.heading,
    subheading: m.subheading,
    selectionMode: m.selection_mode,
    media: mapMediaRef(m.media),
    ctaLabel: m.cta_label,
    ctaUrl: m.cta_url,
    secondaryCtaLabel: m.secondary_cta_label,
    secondaryCtaUrl: m.secondary_cta_url,
    ...(m.config || {}),
    // career_pathways / content_collection: resolved server-side (public
    // anonymous visibility) so these sections need no request of their own.
    resolved: m.resolved || null,
    // Hard load of "/" only: the exact public API data this module's
    // component fetches on mount (backend first_paint.homepage_initial_data),
    // so its first frame matches the server's first paint. HomePage clears
    // it on unmount, so a later visit fetches as before.
    initialData: m.initial_data || null,
  }
}

export async function fetchNavigation() {
  if (!USE_MOCK) return mapNavigation((await apiClient.get('/public/navigation')).data)
  const { primaryNavigation, secondaryNavigation, footerNavigation, socialLinks } = await loadMockNavigation()
  return delay({ primary: primaryNavigation, secondary: secondaryNavigation, footer: footerNavigation, social: socialLinks })
}

// GET /api/v1/public/settings — the one authoritative global site
// identity/branding/contact/social/SEO-defaults payload (see backend
// app/services/site_settings.py). Real-mode failure/empty-state must
// still leave the site usable, so every consumer of `state.site.settings`
// reads through optional chaining rather than assuming this shape is
// present — never a second hard-coded copy of these values that could
// silently drift from what an admin saves.
export function mapSiteSettings(data) {
  return {
    site: {
      name: data.site?.name || null,
      shortName: data.site?.shortName || null,
      tagline: data.site?.tagline || null,
      url: data.site?.url || null,
    },
    branding: { logo: mapMediaRef(data.branding?.logo) },
    contact: { email: data.contact?.email || null },
    social: (data.social || []).map((s) => ({ platform: s.platform, url: s.url, handle: s.handle })),
    seo: {
      defaultTitle: data.seo?.defaultTitle || null,
      defaultDescription: data.seo?.defaultDescription || null,
      defaultOgImage: mapMediaRef(data.seo?.defaultOgImage),
    },
    appearance: { cornerStyle: data.appearance?.cornerStyle || null },
    // Plain-text, server-validated settings (backend engagement_settings.py).
    newsletterPopup: data.newsletterPopup || null,
    newsletterPage: data.newsletterPage || null,
    cookieConsent: data.cookieConsent || null,
    accountPolicy: data.accountPolicy || null,
    tracking: data.tracking || {},
    // AdSense Phase 2: present only while Google's consent message is
    // switched on in Studio (backend ad_consent_settings.py); else null.
    adConsent: mapAdConsent(data.adConsent),
    // AdSense Phase 3: present only while advertising is switched on in
    // Studio; says nothing about the viewer (utils/adEligibility.js).
    advertising: mapAdvertising(data.advertising),
  }
}

export function mapAdConsent(raw) {
  if (raw?.provider !== 'google' || typeof raw.publisherId !== 'string' || !/^pub-[0-9]{16}$/.test(raw.publisherId)) return null
  return { provider: 'google', publisherId: raw.publisherId }
}

// No mock equivalent for the underlying admin form — mock mode only
// needs a stable, real-looking shape for the handful of public
// consumers (Logo, Footer copyright fallback, useSeo, JSON-LD) to read;
// see mock/siteSettings.js.
export async function fetchSiteSettings() {
  if (!USE_MOCK) return mapSiteSettings((await apiClient.get('/public/settings')).data)
  const { siteSettings } = await import('../mock/siteSettings')
  return delay(siteSettings)
}

export async function fetchHomepageModules() {
  // The backend response carries a `meta.updatedAt` cache hint alongside
  // the module array, so the shared response interceptor (see api/client.js)
  // treats it like any other {data: [...], meta} paginated-list response
  // and unwraps it to {items, pagination} rather than a bare array.
  if (!USE_MOCK) return (await apiClient.get('/public/homepage')).data.items.map(mapHomepageModule)
  const { homepageModules } = await loadMockHomepageModules()
  return delay([...homepageModules].filter((m) => m.enabled).sort((a, b) => a.order - b.order))
}

// GET /public/homepage/handpicked — goal-based Handpicked for a signed-in
// reader (never cached, never a page URL). `personalized: false` means keep
// the editorial selection already on the page.
export async function fetchPersonalizedHandpicked() {
  if (USE_MOCK) return { personalized: false }
  return (await apiClient.get('/public/homepage/handpicked')).data
}

// Newsletter archive/subscribe/unsubscribe live in api/newsletter.js —
// import fetchNewsletterArchive / subscribeToNewsletter from there.

// GET /api/v1/partnerships/audience — CMS-editable LinkedIn/newsletter/
// website audience numbers for the About, Community, and Partnerships
// pages' media-kit stats. Never hard-code these into a page component.
export async function fetchAudienceStats() {
  if (!USE_MOCK) return (await apiClient.get('/partnerships/audience')).data
  const { audienceStats } = await loadMockAdmin()
  return delay(audienceStats)
}

// submitPartnershipInquiry lives in api/partnerships.js.
// submitNomination lives in api/nominations.js.
