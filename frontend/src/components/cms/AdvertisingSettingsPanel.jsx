import useSettingsSection from '../../hooks/useSettingsSection'

// Studio -> Settings -> Advertising (Google AdSense, Phase 1). Bare IDs and
// switches only, validated again server-side (backend
// app/services/advertising_settings.py). This release stores the
// configuration and serves /ads.txt; it does not show any ads, load any ad
// script or change the security headers.

const input = 'rounded-control w-full border border-taupe-300 px-3 py-2 text-sm focus:border-burgundy-500 focus:outline-none sm:w-72'
const label = 'block text-xs font-semibold uppercase tracking-wide text-charcoal-600'

const SLOTS = [
  ['inArticle1', 'In-article unit 1', 'After the third paragraph of long articles.'],
  ['inArticle2', 'In-article unit 2', 'Before the sources on long articles.'],
  ['sidebar', 'Article sidebar unit', 'Desktop only, below the fold.'],
  ['listing', 'Listing unit', 'After the first row of long topic or series listings.'],
]

function Toggle({ id, checked, onChange, children, help }) {
  return (
    <div>
      <label htmlFor={id} className="flex items-center gap-2 text-sm font-medium text-charcoal-800">
        <input id={id} type="checkbox" checked={!!checked} onChange={(e) => onChange(e.target.checked)} aria-describedby={`${id}-help`} />
        {children}
      </label>
      <p id={`${id}-help`} className="mt-1 text-xs text-charcoal-600">{help}</p>
    </div>
  )
}

export default function AdvertisingSettingsPanel() {
  const { value, setValue, error, saving, save } = useSettingsSection('advertising')
  if (error) return <p className="text-sm text-burgundy-600">{error}</p>
  if (!value) return <p className="text-sm text-charcoal-600">Loading…</p>
  const slots = value.slots || {}
  const publisherId = (value.publisherId || '').trim()
  const set = (k) => (v) => setValue({ ...value, [k]: v })
  const setSlot = (k) => (e) => setValue({ ...value, slots: { ...slots, [k]: e.target.value } })
  return (
    <div className="max-w-2xl space-y-6">
      <div role="note" className="rounded-control border border-taupe-300 bg-cream-50 p-3 text-sm text-charcoal-700">
        No ads are shown on the site yet. This release stores the AdSense configuration, publishes /ads.txt once a publisher
        ID is saved and can show Google’s certified consent message (below). Ads will also need updated Privacy and Cookie
        policies and the ad-free rules for WSF Circle members and paid content before they can be switched on in a later release.
      </div>
      <div>
        <label htmlFor="ads-publisher" className={label}>AdSense publisher ID</label>
        <input id="ads-publisher" value={value.publisherId || ''} onChange={(e) => set('publisherId')(e.target.value)} placeholder="ca-pub-0000000000000000" maxLength={23} className={`${input} mt-1.5`} aria-describedby="ads-publisher-help" />
        <p id="ads-publisher-help" className="mt-1 text-xs text-charcoal-600">
          From AdSense → Account → Account information. Saving it publishes /ads.txt, which Google checks during site review.
          {value.publisherId ? ' Status: /ads.txt published.' : ' Status: no /ads.txt.'}
        </p>
      </div>
      <Toggle id="ads-enabled" checked={value.enabled} onChange={set('enabled')}
        help={publisherId ? 'Master switch. It has no visible effect in this release.' : 'Save a publisher ID first.'}>
        Advertising enabled
      </Toggle>
      <Toggle id="ads-emergency" checked={value.emergencyOff} onChange={set('emergencyOff')}
        help="Emergency stop. Overrides every other setting and keeps ads off on the next page load. /ads.txt stays published.">
        Emergency off
      </Toggle>
      <Toggle id="ads-test" checked={value.testMode} onChange={set('testMode')}
        help="Request Google test ads only (no impressions or earnings). Keep on for staging.">
        Test mode
      </Toggle>
      <fieldset className="space-y-4">
        <legend className={label}>Ad unit IDs</legend>
        <p className="text-xs text-charcoal-600">Numeric IDs from AdSense → Ads → By ad unit. Leave a unit empty to keep that placement off. Auto ads are not used.</p>
        {SLOTS.map(([key, name, help]) => (
          <div key={key}>
            <label htmlFor={`ads-slot-${key}`} className="block text-sm font-medium text-charcoal-800">{name}</label>
            <input id={`ads-slot-${key}`} value={slots[key] || ''} onChange={setSlot(key)} placeholder="1234567890" inputMode="numeric" maxLength={12} className={`${input} mt-1`} aria-describedby={`ads-slot-${key}-help`} />
            <p id={`ads-slot-${key}-help`} className="mt-1 text-xs text-charcoal-600">{help}</p>
          </div>
        ))}
      </fieldset>
      <button type="button" onClick={() => save({
        enabled: !!value.enabled,
        emergencyOff: !!value.emergencyOff,
        testMode: !!value.testMode,
        publisherId,
        slots: Object.fromEntries(SLOTS.map(([key]) => [key, (slots[key] || '').trim()])),
      })} disabled={saving} className="btn-primary disabled:opacity-60">
        {saving ? 'Saving…' : 'Save advertising'}
      </button>
      <AdConsentSection publisherId={publisherId} />
    </div>
  )
}

// Google Privacy & messaging (AdSense Phase 2). Its own setting, so saving it
// never changes the publisher ID or /ads.txt (backend
// app/services/ad_consent_settings.py).
function AdConsentSection({ publisherId }) {
  const { value, setValue, error, saving, save } = useSettingsSection('ad_consent')
  if (error) return <p className="text-sm text-burgundy-600">{error}</p>
  if (!value) return null
  const on = !!value.googleCmpEnabled
  return (
    <section aria-labelledby="ads-consent-title" className="space-y-4 border-t border-taupe-200 pt-6">
      <h3 id="ads-consent-title" className="font-serif text-lg font-semibold text-charcoal">Consent message (Google Privacy &amp; messaging)</h3>
      <ol className="list-decimal space-y-1 pl-5 text-xs text-charcoal-600">
        <li>In AdSense → Privacy &amp; messaging, create and publish the European regulations message for this site.</li>
        <li>Update the Privacy and Cookie policies to describe Google advertising.</li>
        <li>Then switch the message on here. It does not show ads, and Google decides by region who sees it.</li>
      </ol>
      <Toggle id="ads-cmp" checked={on} onChange={(v) => setValue({ ...value, googleCmpEnabled: v })}
        help={publisherId
          ? 'Loads Google’s consent tag on public pages (never checkout, purchase or account pages). Visitors outside the EEA, the UK and Switzerland keep using WSF’s own cookie choices.'
          : 'Save a publisher ID first.'}>
        Show Google’s consent message
      </Toggle>
      <button type="button" onClick={() => save({ googleCmpEnabled: on })} disabled={saving} className="btn-secondary disabled:opacity-60">
        {saving ? 'Saving…' : 'Save consent message'}
      </button>
    </section>
  )
}
