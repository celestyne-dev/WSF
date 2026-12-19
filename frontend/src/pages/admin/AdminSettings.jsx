import { useCallback, useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { toast } from 'react-toastify'
import { fetchAdminSettings, saveAdminSettings } from '../../api/admin'
import AdminPageHeader from '../../components/cms/AdminPageHeader'
import MediaPicker from '../../components/cms/MediaPicker'
import AppearanceSettingsPanel from '../../components/cms/AppearanceSettingsPanel'
import { CookieConsentSettingsPanel, NewsletterPageSettingsPanel, NewsletterPopupSettingsPanel, CommentSettingsPanel, RetentionSettingsPanel, AccountPolicySettingsPanel } from '../../components/cms/EngagementSettingsPanels'
import TrackingSettingsPanel from '../../components/cms/TrackingSettingsPanel'
import AdvertisingSettingsPanel from '../../components/cms/AdvertisingSettingsPanel'
import PaymentSettingsPanel from '../../components/cms/PaymentSettingsPanel'
import CommerceActivationPanel from '../../components/cms/CommerceActivationPanel'
import PageLoader from '../../components/ui/PageLoader'
import EmptyState from '../../components/ui/EmptyState'
import { mapMediaRef } from '../../utils/media'
import UnsavedChangesDialog from '../../components/cms/UnsavedChangesDialog'
import useUnsavedChangesGuard from '../../hooks/useUnsavedChangesGuard'
import { SettingsDirtyContext, sameSettings } from '../../hooks/useSettingsDirty'

const TABS = ['Site Identity', 'Appearance', 'Navigation', 'Footer', 'Newsletter', 'Newsletter popup', 'Cookie consent', 'Comments', 'Retention', 'Accounts', 'Media Kit', 'Payments', 'Integrations', 'Advertising']

const DEFAULT_IDENTITY = {
  siteName: 'Women Shaping Futures',
  shortName: '',
  tagline: '',
  contactEmail: '',
  postalAddress: '',
  seoDefaultTitle: '',
  seoDefaultDescription: '',
}

const DEFAULT_AUDIENCE = {
  linkedinFollowers: 0,
  linkedinAvgReach: 0,
  linkedinEngagementRate: 0,
  newsletterSubscribers: 0,
  monthlyWebsiteVisitors: 0,
  monthlyPageViews: 0,
  countriesReached: 0,
  audienceGeography: [],
}

export default function AdminSettings() {
  const [tab, setTab] = useState(TABS[0]) // 'Site Identity', where #postal-address lives
  const [identity, setIdentity] = useState(DEFAULT_IDENTITY)
  const [logoMedia, setLogoMedia] = useState(null)
  const [ogImageMedia, setOgImageMedia] = useState(null)
  const [audience, setAudience] = useState(undefined)
  const [error, setError] = useState(null)
  const [saving, setSaving] = useState(false)
  const [savingIdentity, setSavingIdentity] = useState(false)
  // Hardening C3: the SAVED address decides the status shown (not unsaved typing).
  const [savedPostalAddress, setSavedPostalAddress] = useState(null)
  const location = useLocation()
  const navigate = useNavigate()
  // Batch E: unsaved-edit protection across the independently saved
  // sections (see hooks/useSettingsDirty.js — no browser draft storage).
  const [dirtySections, setDirtySections] = useState({})
  const [savedIdentityForm, setSavedIdentityForm] = useState(null)
  const [savedAudience, setSavedAudience] = useState(null)
  const [pendingLeave, setPendingLeave] = useState(null)
  const reportDirty = useCallback((key, isDirty) => {
    setDirtySections((prev) => (!!prev[key] === isDirty ? prev : { ...prev, [key]: isDirty }))
  }, [])
  const identityDirty = savedIdentityForm !== null
    && !sameSettings({ ...identity, logo: logoMedia?.id ?? null, og: ogImageMedia?.id ?? null }, savedIdentityForm)
  const audienceDirty = savedAudience !== null && audience !== undefined && !sameSettings(audience, savedAudience)
  const dirty = identityDirty || audienceDirty || Object.values(dirtySections).some(Boolean)
  useUnsavedChangesGuard(dirty, (href) => setPendingLeave({ href }))

  function selectTab(next) {
    if (next === tab) return
    if (dirty) setPendingLeave({ tab: next })
    else setTab(next)
  }

  function discardAndLeave() {
    const target = pendingLeave
    setPendingLeave(null)
    if (!target) return
    // Discarding returns the page's own sections to what was last saved;
    // a panel's unsaved edits are dropped when it unmounts.
    if (savedIdentityForm) {
      const { logo: _logo, og: _og, ...savedIdentityFields } = savedIdentityForm
      setIdentity(savedIdentityFields)
      setLogoMedia((cur) => (cur?.id === savedIdentityForm.logo ? cur : savedLogoRef))
      setOgImageMedia((cur) => (cur?.id === savedIdentityForm.og ? cur : savedOgRef))
    }
    if (savedAudience) setAudience(savedAudience)
    setDirtySections({})
    if (target.tab) setTab(target.tab)
    else if (target.href) setTimeout(() => navigate(target.href), 0)
  }
  const postalLink = location.hash === '#postal-address'

  useEffect(() => {
    let active = true
    fetchAdminSettings()
      .then((data) => {
        if (!active) return
        setAudience({ ...DEFAULT_AUDIENCE, ...(data.audience_stats || {}) })
        const savedIdentity = data.site_identity || {}
        setIdentity({
          siteName: savedIdentity.siteName || DEFAULT_IDENTITY.siteName,
          shortName: savedIdentity.shortName || '',
          tagline: savedIdentity.tagline || '',
          contactEmail: savedIdentity.contactEmail || '',
          postalAddress: savedIdentity.postalAddress || '',
          seoDefaultTitle: savedIdentity.seoDefaultTitle || '',
          seoDefaultDescription: savedIdentity.seoDefaultDescription || '',
        })
        setLogoMedia(mapMediaRef(savedIdentity.logo))
        setOgImageMedia(mapMediaRef(savedIdentity.ogImage))
        setSavedPostalAddress(savedIdentity.postalAddress || '')
        rememberSaved(savedIdentity)
        setSavedAudience({ ...DEFAULT_AUDIENCE, ...(data.audience_stats || {}) })
      })
      .catch(() => active && setError('Something went wrong loading settings. Please try again.'))
    return () => {
      active = false
    }
  }, [])

  const [savedLogoRef, setSavedLogoRef] = useState(null)
  const [savedOgRef, setSavedOgRef] = useState(null)
  function rememberSaved(savedIdentity) {
    const logo = mapMediaRef(savedIdentity.logo)
    const og = mapMediaRef(savedIdentity.ogImage)
    setSavedLogoRef(logo)
    setSavedOgRef(og)
    setSavedIdentityForm({
      siteName: savedIdentity.siteName || DEFAULT_IDENTITY.siteName,
      shortName: savedIdentity.shortName || '',
      tagline: savedIdentity.tagline || '',
      contactEmail: savedIdentity.contactEmail || '',
      postalAddress: savedIdentity.postalAddress || '',
      seoDefaultTitle: savedIdentity.seoDefaultTitle || '',
      seoDefaultDescription: savedIdentity.seoDefaultDescription || '',
      logo: logo?.id ?? null,
      og: og?.id ?? null,
    })
  }

  function updateAudience(field, value) {
    setAudience((prev) => ({ ...prev, [field]: value }))
  }

  function updateIdentity(field, value) {
    setIdentity((prev) => ({ ...prev, [field]: value }))
  }

  async function handleSave() {
    setSaving(true)
    try {
      await saveAdminSettings({ audience_stats: audience })
      setSavedAudience(audience)
      toast.success('Settings saved.')
    } catch {
      toast.error('Something went wrong saving settings. Please try again.')
    } finally {
      setSaving(false)
    }
  }

  async function handleSaveIdentity() {
    setSavingIdentity(true)
    try {
      const saved = await saveAdminSettings({
        site_identity: {
          ...identity,
          logoMediaId: logoMedia?.id ?? null,
          ogImageMediaId: ogImageMedia?.id ?? null,
        },
      })
      const savedIdentity = saved.site_identity || {}
      setIdentity({
        siteName: savedIdentity.siteName || DEFAULT_IDENTITY.siteName,
        shortName: savedIdentity.shortName || '',
        tagline: savedIdentity.tagline || '',
        contactEmail: savedIdentity.contactEmail || '',
        postalAddress: savedIdentity.postalAddress || '',
        seoDefaultTitle: savedIdentity.seoDefaultTitle || '',
        seoDefaultDescription: savedIdentity.seoDefaultDescription || '',
      })
      setLogoMedia(mapMediaRef(savedIdentity.logo))
      setOgImageMedia(mapMediaRef(savedIdentity.ogImage))
      setSavedPostalAddress(savedIdentity.postalAddress || '')
      rememberSaved(savedIdentity)
      toast.success('Site identity saved.')
    } catch (err) {
      const message = err?.response?.data?.error?.message
      toast.error(message || 'Something went wrong saving site identity. Please try again.')
    } finally {
      setSavingIdentity(false)
    }
  }

  // A link to /admin/settings#postal-address opens Site Identity and moves
  // focus to the field once it has loaded.
  useEffect(() => {
    if (!postalLink || audience === undefined || tab !== 'Site Identity') return
    const field = document.getElementById('settings-postal-address')
    field?.scrollIntoView({ block: 'center' })
    field?.focus()
  }, [postalLink, audience, tab])

  if (error) return <EmptyState title="Couldn't load settings" description={error} />
  if (audience === undefined) return <PageLoader />

  return (
    <SettingsDirtyContext.Provider value={reportDirty}>
    <div>
      <UnsavedChangesDialog
        open={!!pendingLeave}
        canSave={false}
        description="This settings section has changes that have not been saved. Keep editing and save them, or discard them and continue."
        onCancel={() => setPendingLeave(null)}
        onDiscard={discardAndLeave}
      />
      <AdminPageHeader title="Settings" description="Site-wide configuration — identity, navigation, footer, and integrations." />

      <div className="flex flex-wrap gap-1 border-b border-taupe-200">
        {TABS.map((t) => (
          <button
            key={t}
            type="button"
            onClick={() => selectTab(t)}
            aria-pressed={tab === t}
            className={`px-4 py-2.5 text-sm font-medium ${tab === t ? 'border-b-2 border-burgundy-600 text-burgundy-600' : 'text-charcoal-600'}`}
          >
            {t}
          </button>
        ))}
      </div>

      <div className="max-w-xl py-6">
        {tab === 'Site Identity' && (
          <div className="space-y-6">
            <div className="space-y-4">
              <p className="text-xs font-semibold uppercase tracking-wide text-charcoal-500">Site identity</p>
              <div>
                <label htmlFor="settings-site-name" className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">
                  Site name
                </label>
                <input
                  id="settings-site-name"
                  value={identity.siteName}
                  onChange={(e) => updateIdentity('siteName', e.target.value)}
                  maxLength={80}
                  required
                  className="mt-1.5 w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none"
                />
                <p className="mt-1 text-xs text-charcoal-500">
                  The public name of the site — used in the header, footer copyright, and page titles.
                </p>
              </div>
              <div>
                <label htmlFor="settings-short-name" className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">
                  Short name (optional)
                </label>
                <input
                  id="settings-short-name"
                  value={identity.shortName}
                  onChange={(e) => updateIdentity('shortName', e.target.value)}
                  maxLength={40}
                  placeholder="WSF"
                  className="mt-1.5 w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none"
                />
              </div>
              <div>
                <label htmlFor="settings-tagline" className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">
                  Tagline (optional)
                </label>
                <input
                  id="settings-tagline"
                  value={identity.tagline}
                  onChange={(e) => updateIdentity('tagline', e.target.value)}
                  maxLength={160}
                  className="mt-1.5 w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none"
                />
              </div>
              <div>
                <p className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">Public site URL</p>
                <p className="mt-1.5 text-sm text-charcoal-600">
                  Configured via the server's <code className="bg-taupe-100 px-1">FRONTEND_URL</code> environment
                  variable, not editable here — an incorrect domain would break routing and CORS, so this stays
                  environment-controlled.
                </p>
              </div>
            </div>

            <div className="space-y-4 border-t border-taupe-200 pt-6">
              <p className="text-xs font-semibold uppercase tracking-wide text-charcoal-500">Branding</p>
              <MediaPicker label="Logo" aspect={3 / 1} value={logoMedia} onChange={setLogoMedia} />
              <MediaPicker label="Default social-sharing image" aspect={1.91 / 1} value={ogImageMedia} onChange={setOgImageMedia} />
            </div>

            <div className="space-y-4 border-t border-taupe-200 pt-6">
              <p className="text-xs font-semibold uppercase tracking-wide text-charcoal-500">Public contact</p>
              <div>
                <label htmlFor="settings-contact-email" className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">
                  Contact email (optional)
                </label>
                <input
                  id="settings-contact-email"
                  type="email"
                  value={identity.contactEmail}
                  onChange={(e) => updateIdentity('contactEmail', e.target.value)}
                  placeholder="hello@womenshapingfutures.org"
                  className="mt-1.5 w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none"
                />
                <p className="mt-1 text-xs text-charcoal-500">
                  A genuinely public address only — never a personal or internal staff email.
                </p>
              </div>
              <div id="postal-address">
                <div className="flex flex-wrap items-center gap-2">
                  <label htmlFor="settings-postal-address" className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">
                    Postal address for email footers
                  </label>
                  {savedPostalAddress !== null && (
                    <span data-postal-status className={`px-2 py-0.5 text-[11px] font-semibold ${savedPostalAddress.trim() ? 'bg-emerald-50 text-emerald-800' : 'bg-amber-100 text-amber-900'}`}>
                      {savedPostalAddress.trim() ? 'Set' : 'Not set'}
                    </span>
                  )}
                </div>
                <textarea
                  id="settings-postal-address"
                  rows={2}
                  maxLength={300}
                  value={identity.postalAddress}
                  onChange={(e) => updateIdentity('postalAddress', e.target.value)}
                  aria-describedby="settings-postal-address-hint"
                  className="mt-1.5 w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none"
                />
                <p id="settings-postal-address-hint" className="mt-1 text-xs text-charcoal-500">
                  Shown in the footer of every WSF email (“Women Shaping Futures · address · Privacy Policy”). Plain text,
                  your organisation’s real address. While blank, footers omit it; complete it before sending newsletter marketing.
                </p>
                {savedPostalAddress !== null && !savedPostalAddress.trim() && (
                  <div className="mt-2 border border-amber-300 bg-amber-50 p-3 text-xs text-charcoal" role="status">
                    <p className="font-semibold">What depends on this address</p>
                    <ul className="mt-1 list-disc space-y-0.5 pl-4">
                      <li><strong>Marketing (wait until it is set):</strong> WSF Weekly newsletter issues and any subscriber export used for a marketing send. The newsletter overview, issue export and subscriber export show a warning while it is blank.</li>
                      <li><strong>Transactional email (never blocked):</strong> password resets, email verification, purchase receipts and access links, enrolment and registration confirmations, newsletter confirmation links. Their footer leaves the address out until it is set.</li>
                    </ul>
                    <p className="mt-1">Enter only the organisation’s real address. Setting it is one requirement for marketing email, not proof of legal compliance.</p>
                  </div>
                )}
              </div>
            </div>

            <div className="space-y-4 border-t border-taupe-200 pt-6">
              <p className="text-xs font-semibold uppercase tracking-wide text-charcoal-500">Social profiles</p>
              <p className="text-sm text-charcoal-600">
                Real LinkedIn/Instagram/etc. profile URLs are managed on the dedicated{' '}
                <Link to="/admin/footer" className="font-semibold text-burgundy-600 hover:underline">
                  Footer
                </Link>{' '}
                page (one editable URL per platform) — Site Settings and the public site both read that same list,
                so there's never a second, conflicting copy of a profile URL.
              </p>
            </div>

            <div className="space-y-4 border-t border-taupe-200 pt-6">
              <p className="text-xs font-semibold uppercase tracking-wide text-charcoal-500">SEO defaults</p>
              <div>
                <label htmlFor="settings-seo-title" className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">
                  Default page title (optional)
                </label>
                <input
                  id="settings-seo-title"
                  value={identity.seoDefaultTitle}
                  onChange={(e) => updateIdentity('seoDefaultTitle', e.target.value)}
                  maxLength={70}
                  className="mt-1.5 w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none"
                />
                <p className="mt-1 text-xs text-charcoal-500">
                  Fallback only — a page or article's own SEO title always takes priority over this.
                </p>
              </div>
              <div>
                <label htmlFor="settings-seo-description" className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">
                  Default meta description (optional)
                </label>
                <textarea
                  id="settings-seo-description"
                  value={identity.seoDefaultDescription}
                  onChange={(e) => updateIdentity('seoDefaultDescription', e.target.value)}
                  maxLength={300}
                  rows={3}
                  className="mt-1.5 w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none"
                />
              </div>
            </div>

            <button type="button" onClick={handleSaveIdentity} disabled={savingIdentity} className="btn-primary disabled:opacity-60">
              {savingIdentity ? 'Saving…' : 'Save site identity'}
            </button>
          </div>
        )}

        {tab === 'Navigation' && (
          <p className="text-sm text-charcoal-600">
            Primary and footer navigation are managed via GET/PUT <code className="bg-taupe-100 px-1">/api/v1/admin/navigation</code> — add, rename, reorder, and hide menu items without a deploy.
          </p>
        )}

        {tab === 'Footer' && (
          <p className="text-sm text-charcoal-600">
            Footer branding, link groups, social links, the newsletter CTA copy, contact info, and copyright are managed on the dedicated{' '}
            <Link to="/admin/footer" className="font-semibold text-burgundy-600 hover:underline">
              Footer
            </Link>{' '}
            page.
          </p>
        )}

        {tab === 'Newsletter' && (
          <p className="max-w-2xl text-sm text-charcoal-600">
            Signups are single opt-in: a subscriber is active as soon as they submit a signup form (the time and the consent wording
            version are recorded). Double opt-in (a confirmation email before activation) is not implemented. Sender name and
            reply-to are not configurable here yet.
          </p>
        )}
        {tab === 'Newsletter' && (
          <div className="mt-8">
            <NewsletterPageSettingsPanel />
          </div>
        )}

        {tab === 'Newsletter popup' && <NewsletterPopupSettingsPanel />}

        {tab === 'Cookie consent' && <CookieConsentSettingsPanel />}

        {tab === 'Comments' && <CommentSettingsPanel />}

        {tab === 'Retention' && <RetentionSettingsPanel />}
        {tab === 'Accounts' && <AccountPolicySettingsPanel />}

        {tab === 'Media Kit' && (
          <div className="space-y-4">
            <p className="text-sm text-charcoal-600">
              These numbers power the Partnerships page and media kit — updating them here is the only place they need to change; nothing is hard-coded in the site.
            </p>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label htmlFor="settings-audience-linkedinFollowers" className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">LinkedIn followers</label>
                <input id="settings-audience-linkedinFollowers" type="number" value={audience.linkedinFollowers} onChange={(e) => updateAudience('linkedinFollowers', Number(e.target.value))} className="mt-1.5 w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
              </div>
              <div>
                <label htmlFor="settings-audience-linkedinAvgReach" className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">LinkedIn average reach / post</label>
                <input id="settings-audience-linkedinAvgReach" type="number" value={audience.linkedinAvgReach} onChange={(e) => updateAudience('linkedinAvgReach', Number(e.target.value))} className="mt-1.5 w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
              </div>
              <div>
                <label htmlFor="settings-audience-linkedinEngagementRate" className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">LinkedIn engagement rate</label>
                <input id="settings-audience-linkedinEngagementRate" type="number" step="0.001" value={audience.linkedinEngagementRate} onChange={(e) => updateAudience('linkedinEngagementRate', Number(e.target.value))} className="mt-1.5 w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
              </div>
              <div>
                <label htmlFor="settings-audience-newsletterSubscribers" className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">Newsletter subscribers</label>
                <input id="settings-audience-newsletterSubscribers" type="number" value={audience.newsletterSubscribers} onChange={(e) => updateAudience('newsletterSubscribers', Number(e.target.value))} className="mt-1.5 w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
              </div>
              <div>
                <label htmlFor="settings-audience-monthlyWebsiteVisitors" className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">Monthly website visitors</label>
                <input id="settings-audience-monthlyWebsiteVisitors" type="number" value={audience.monthlyWebsiteVisitors} onChange={(e) => updateAudience('monthlyWebsiteVisitors', Number(e.target.value))} className="mt-1.5 w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
              </div>
              <div>
                <label htmlFor="settings-audience-monthlyPageViews" className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">Monthly page views</label>
                <input id="settings-audience-monthlyPageViews" type="number" value={audience.monthlyPageViews} onChange={(e) => updateAudience('monthlyPageViews', Number(e.target.value))} className="mt-1.5 w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
              </div>
              <div>
                <label htmlFor="settings-audience-countriesReached" className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">Countries reached</label>
                <input id="settings-audience-countriesReached" type="number" value={audience.countriesReached} onChange={(e) => updateAudience('countriesReached', Number(e.target.value))} className="mt-1.5 w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
              </div>
            </div>

            {audience.audienceGeography.length > 0 && (
              <div className="pt-2">
                <p className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">Audience geography (region / %)</p>
                <div className="mt-2 space-y-2">
                  {audience.audienceGeography.map((g, i) => (
                    <div key={g.region} className="flex items-center gap-3">
                      <span className="w-48 text-sm text-charcoal-600">{g.region}</span>
                      <input
                        type="number"
                        aria-label={`${g.region} audience share (%)`}
                        value={g.percent}
                        onChange={(e) => {
                          const next = [...audience.audienceGeography]
                          next[i] = { ...g, percent: Number(e.target.value) }
                          updateAudience('audienceGeography', next)
                        }}
                        className="w-24 border border-taupe-300 px-3 py-1.5 text-sm focus:border-burgundy-500 focus:outline-none"
                      />
                      <span className="text-sm text-charcoal-600">%</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {tab === 'Appearance' && <AppearanceSettingsPanel />}

        {tab === 'Payments' && <><PaymentSettingsPanel /><CommerceActivationPanel /></>}

        {tab === 'Integrations' && <TrackingSettingsPanel />}
        {tab === 'Advertising' && <AdvertisingSettingsPanel />}

        {tab === 'Media Kit' && (
          <button type="button" onClick={handleSave} disabled={saving} className="btn-primary mt-6 disabled:opacity-60">
            {saving ? 'Saving…' : 'Save changes'}
          </button>
        )}
      </div>
    </div>
    </SettingsDirtyContext.Provider>
  )
}
