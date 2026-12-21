import useSettingsSection from '../../hooks/useSettingsSection'

// Studio -> Settings -> Advertising (Google AdSense). Bare IDs and switches
// only, validated again server-side (backend
// app/services/advertising_settings.py). Wording reviewed in Phase 5 against
// what the code actually does: Phase 4 manual units on eligible stories
// (simulated in test mode), Phase 2 Google consent message, Phase 5 US state
// privacy signals. Nothing here is switched on by default.

const input = 'rounded-control w-full border border-taupe-300 px-3 py-2 text-sm focus:border-burgundy-500 focus:outline-none sm:w-72'
const label = 'block text-xs font-semibold uppercase tracking-wide text-charcoal-600'

const SLOTS = [
  ['inArticle1', 'In-article unit 1', 'After the third paragraph of long articles.'],
  ['inArticle2', 'In-article unit 2', 'Before the sources on long articles.'],
  ['sidebar', 'Article sidebar unit', 'Desktop only, below the fold.'],
  ['listing', 'Listing unit', 'Saved for a later release: nothing renders this placement yet.'],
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
      <div role="note" className="space-y-2 rounded-control border border-taupe-300 bg-cream-50 p-3 text-sm text-charcoal-700">
        <p>
          Ads appear only on published, substantial stories, and only when every check passes: advertising on, emergency off,
          the story eligible (not sponsored, not marked “No advertising on this story”), the reader not an active WSF Circle
          member, and the reader’s privacy choices allow it. Checkout, account, sign-in, Studio, legal, error pages, paid books,
          courses, lessons, downloads and Circle pages never carry ads. Auto ads are never used.
        </p>
        <p className="font-semibold">Before real ads (test mode off), all of these must be true:</p>
        <ul className="list-disc space-y-0.5 pl-5 text-xs">
          <li>Google has approved the site in AdSense (Sites shows “Ready”).</li>
          <li>The Privacy Policy and Cookie Policy describe Google advertising, consent choices and US privacy opt-outs.</li>
          <li>The European regulations and US state regulations messages are published in AdSense → Privacy &amp; messaging, and
            “Show Google’s consent message” (below) is on. Without it, real ad units never load.</li>
          <li>Ad unit IDs are entered for the placements you want.</li>
        </ul>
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
        help={publisherId
          ? 'Master switch. On: eligible stories may show ad placements (simulated in test mode, real Google ads when test mode is off). Off: no placements anywhere.'
          : 'Save a publisher ID first.'}>
        Advertising enabled
      </Toggle>
      <Toggle id="ads-emergency" checked={value.emergencyOff} onChange={set('emergencyOff')}
        help="Emergency stop. Overrides every other setting. New pages show no ads at once. Pages already open check about once a minute while an ad is on screen and remove it at their next check; a tab in the background checks as soon as the reader returns to it. If that check fails, the ad is removed too. Ads already shown cannot be recalled. /ads.txt stays published.">
        Emergency off
      </Toggle>
      <Toggle id="ads-test" checked={value.testMode} onChange={set('testMode')}
        help="On (default): placements show a labelled SIMULATED unit, to Studio staff only; nothing is requested from Google, so there are no impressions, clicks or earnings, and readers see nothing. Off: real Google ad units (only with the consent message on).">
        Test mode
      </Toggle>
      <fieldset className="space-y-4">
        <legend className={label}>Ad unit IDs</legend>
        <p className="text-xs text-charcoal-600">Numeric IDs of manual display units from AdSense → Ads → By ad unit. Leave a unit empty to keep that placement off. Each unit is requested once per page view and never refreshed. Auto ads are not used.</p>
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

// Google Privacy & messaging (AdSense Phase 2; US state privacy, Phase 5).
// Its own setting, so saving it never changes the publisher ID or /ads.txt
// (backend app/services/ad_consent_settings.py).
function AdConsentSection({ publisherId }) {
  const { value, setValue, error, saving, save } = useSettingsSection('ad_consent')
  if (error) return <p className="text-sm text-burgundy-600">{error}</p>
  if (!value) return null
  const on = !!value.googleCmpEnabled
  return (
    <section aria-labelledby="ads-consent-title" className="space-y-4 border-t border-taupe-200 pt-6">
      <h3 id="ads-consent-title" className="font-serif text-lg font-semibold text-charcoal">Consent message (Google Privacy &amp; messaging)</h3>
      <ol className="list-decimal space-y-1 pl-5 text-xs text-charcoal-600">
        <li>In AdSense → Privacy &amp; messaging, create and publish the European regulations message and the US state regulations
          message for this site. The messages, languages and states are managed in AdSense, not here.</li>
        <li>Update the Privacy and Cookie policies to describe Google advertising, consent withdrawal, US privacy opt-outs and Global Privacy Control.</li>
        <li>Then switch the message on here. It shows no ads by itself; Google decides by region which message, if any, a visitor sees.</li>
      </ol>
      <ul className="list-disc space-y-1 pl-5 text-xs text-charcoal-600">
        <li><strong>European consent</strong> (EEA, UK, Switzerland): Google’s message records the visitor’s advertising choices for
          Google and its partners. Readers reopen it from “Cookie settings” → “Google advertising choices”.</li>
        <li><strong>US state privacy</strong>: Google shows its “Do Not Sell or Share My Personal Information” link. WSF reads the
          resulting signal (read-only) and requests no ads for a reader who opted out of sale, sharing or targeted advertising.</li>
        <li><strong>Everywhere</strong>: no ads until the reader has made a cookie choice; none with Marketing off (outside Europe) or
          with Global Privacy Control; none while Google’s signals are loading, missing or failed.</li>
      </ul>
      <Toggle id="ads-cmp" checked={on} onChange={(v) => setValue({ ...value, googleCmpEnabled: v })}
        help={publisherId
          ? 'Loads Google’s consent tag on public pages (never checkout, purchase or account pages). Required for real ads.'
          : 'Save a publisher ID first.'}>
        Show Google’s consent message
      </Toggle>
      <button type="button" onClick={() => save({ googleCmpEnabled: on })} disabled={saving} className="btn-secondary disabled:opacity-60">
        {saving ? 'Saving…' : 'Save consent message'}
      </button>
    </section>
  )
}
