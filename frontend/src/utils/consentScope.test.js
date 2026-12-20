// Hardening Batch C1: cookie consent decides only which OPTIONAL browser
// technologies run. It must never decide whether someone can sign in, buy,
// learn or subscribe to the newsletter (which has its own double opt-in).
// This pins every module that reads the consent state, so a new reader is a
// deliberate, reviewed change.
import test from 'node:test'
import assert from 'node:assert/strict'
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join, relative } from 'node:path'

const SRC = new URL('..', import.meta.url).pathname
function files(dir) {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name)
    if (statSync(path).isDirectory()) return files(path)
    return /\.jsx?$/.test(name) && !name.includes('.test.') ? [path] : []
  })
}
const readers = files(SRC)
  .filter((f) => /from ['"][./]*(utils\/)?consent(\.js)?['"]/.test(readFileSync(f, 'utf8')))
  .map((f) => relative(SRC, f))
  .sort()

test('only consent UI, optional trackers, media players and popup storage read cookie consent', () => {
  assert.deepEqual(readers, [
    'components/ads/AdPlacement.jsx', // AdSense Phase 3/4: consent gate on top of the server's eligibility, then the unit
    'components/consent/AdConsentManager.jsx', // AdSense Phase 2: Marketing -> Consent Mode ad signals (switched on in Studio only)
    'components/consent/CookieConsent.jsx', // the banner and Cookie settings
    'components/consent/TrackingManager.jsx', // GA4 / LinkedIn / Meta (configured + consented only)
    'components/layout/Footer.jsx', // "Cookie settings" link
    'components/learning/AudioBlock.jsx', // third-party podcast players (click-to-load)
    'components/newsletter/NewsletterPopup.jsx', // popup dismissal storage mode only
    'components/ui/VideoEmbed.jsx', // third-party video players (click-to-load)
    'layouts/PublicLayout.jsx', // mounts the banner
    'utils/analytics.js', // first-party analytics events
    'utils/referral.js', // D6a: referral code kept beyond the page only with marketing consent
  ])
})

test('newsletter signup, checkout, purchases and learning never depend on cookie consent', () => {
  const independent = files(SRC).filter((f) => /(api\/(newsletter|checkout|learning|learningEnrollments|purchases|auth)\.js|pages\/(Checkout|Purchase|Learning|Lesson|Course|Login|Signup)[^/]*\.jsx)$/.test(f))
  assert.ok(independent.length >= 3, `found ${independent.length} modules`)
  for (const f of independent) {
    const text = readFileSync(f, 'utf8')
    assert.doesNotMatch(text, /hasConsent\(|utils\/consent['"]/, relative(SRC, f))
  }
  // The popup reads Preferences only to choose session vs persistent storage.
  const popup = readFileSync(join(SRC, 'components/newsletter/NewsletterPopup.jsx'), 'utf8')
  assert.deepEqual([...popup.matchAll(/hasConsent\('(\w+)'\)/g)].map((m) => m[1]), ['preferences'])
  assert.match(popup, /popupStorageFor\(hasConsent\('preferences'\)/)
})

test('lesson reflections and checklists are stored without consent and never sent', () => {
  const blocks = readFileSync(join(SRC, 'components/learning/LearningBlocks.jsx'), 'utf8')
  assert.doesNotMatch(blocks, /hasConsent\(/)
  assert.match(blocks, /localStorage\.setItem/)
})
