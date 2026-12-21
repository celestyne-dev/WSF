// AdSense Phase 3: browser side of advertising eligibility. The server
// decides; these check that the browser asks at the right time, never shows
// anything while unsure, and adds consent on top. Fictional data only.
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'
import {
  ANSWER_TTL_MS,
  FAILURE_TTL_MS,
  adConsentGate,
  createAdEligibilityStore,
  createAdTabSync,
  isAdSafeLocation,
  mapAdvertising,
  resolveAdDecision,
  viewerKey,
} from './adEligibility.js'

const ELIGIBLE = { eligible: true, reason: 'eligible', testMode: true }
const MEMBER = { eligible: false, reason: 'ad_free_member', testMode: true }
const page = (viewer = 'anon', slug = 'fictional-story') => ({ viewer, kind: 'article', slug })

function deferred() {
  let resolve
  let reject
  const promise = new Promise((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

// --- Public flag ------------------------------------------------------------------------------

test('advertising flag maps only an explicit active=true', () => {
  assert.equal(mapAdvertising(undefined), null)
  assert.equal(mapAdvertising({}), null)
  assert.equal(mapAdvertising({ active: 'true' }), null)
  const none = { inArticle1: '', inArticle2: '', sidebar: '' }
  const test1 = { active: true, testMode: true, publisherId: null, slots: none }
  assert.deepEqual(mapAdvertising({ active: true, testMode: true }), test1)
  assert.deepEqual(mapAdvertising({ active: true }), test1)
  // Live mode without a valid publisher ID is treated as test mode.
  assert.deepEqual(mapAdvertising({ active: true, testMode: false }), test1)
  assert.deepEqual(mapAdvertising({ active: true, testMode: false, publisherId: 'ca-pub-123' }), test1)
  // Test mode never keeps IDs, even if some were sent.
  assert.deepEqual(mapAdvertising({ active: true, testMode: true, publisherId: 'ca-pub-0000000000000001', slots: { inArticle1: '1111111111' } }), test1)
  assert.deepEqual(
    mapAdvertising({
      active: true,
      testMode: false,
      publisherId: 'ca-pub-0000000000000001',
      slots: { inArticle1: '1111111111', inArticle2: 'abc', sidebar: '33333333333333', listing: '4444444444' },
    }),
    { active: true, testMode: false, publisherId: 'ca-pub-0000000000000001', slots: { inArticle1: '1111111111', inArticle2: '', sidebar: '' } },
  )
})

// --- Locations --------------------------------------------------------------------------------

test('only plain public story URLs are ad-safe', () => {
  assert.equal(isAdSafeLocation({ pathname: '/fictional-story' }), true)
  assert.equal(isAdSafeLocation({ pathname: '/learning-to-lead' }), true) // not the /learning section
  assert.equal(isAdSafeLocation({ pathname: '/fictional-story', hash: '#a-heading' }), true)
  for (const pathname of [
    '/admin', '/admin/articles/4', '/account', '/account/membership', '/login', '/register', '/forgot-password',
    '/reset-password', '/change-password', '/checkout/resources/x', '/checkout/complete', '/purchases/access',
    '/recover-purchases', '/circle', '/circle/checkout/callback', '/learning', '/learning/x/lessons/3',
    '/resources', '/resources/a-book', '/shop', '/shop/x', '/submit', '/nominate', '/verify-email/abc',
    '/newsletter/confirm/abc', '/newsletter/unsubscribe/abc', '/account/deletion/cancel/abc', '',
  ]) {
    assert.equal(isAdSafeLocation({ pathname }), false, pathname)
  }
})

test('a URL carrying a token or private reference is never ad-safe', () => {
  for (const search of ['?token=abc', '?reference=wsf_1', '?trxref=x', '?access=1', '?Email=a@b.c', '?code=1', '?order=WSF-1']) {
    assert.equal(isAdSafeLocation({ pathname: '/fictional-story', search }), false, search)
  }
  assert.equal(isAdSafeLocation({ pathname: '/fictional-story', search: '?utm_source=newsletter' }), true)
  assert.equal(isAdSafeLocation({ pathname: '/fictional-story', hash: '#token=abc' }), false)
  assert.equal(isAdSafeLocation({ pathname: '/fictional-story', hash: `#${'x'.repeat(100)}` }), false)
})

// --- Consent ----------------------------------------------------------------------------------

test('no decision yet means no advertising', () => {
  assert.deepEqual(adConsentGate({ consent: { decided: false } }), { allowed: false, reason: 'consent_pending' })
  assert.deepEqual(adConsentGate({}), { allowed: false, reason: 'consent_pending' })
})

test('without Google consent message: Marketing decides; GPC is a hard no; live units need the CMP', () => {
  assert.deepEqual(adConsentGate({ consent: { decided: true, marketing: true, gpc: false } }), { allowed: true, personalised: true, cmpOff: true })
  assert.deepEqual(adConsentGate({ consent: { decided: true, marketing: false, gpc: false } }), { allowed: false, reason: 'marketing_declined' })
  assert.deepEqual(adConsentGate({ consent: { decided: true, marketing: true, gpc: true } }), { allowed: false, reason: 'gpc_opt_out' })
})

test('with Google consent message: unknown or failed means no advertising', () => {
  const consent = { decided: true, marketing: true, gpc: false }
  assert.deepEqual(adConsentGate({ consent, cmp: { configured: true } }), { allowed: false, reason: 'cmp_pending' })
  assert.deepEqual(adConsentGate({ consent, cmp: { configured: true, failed: true, gdprApplies: false } }), { allowed: false, reason: 'cmp_failed' })
  assert.deepEqual(adConsentGate({ consent, cmp: { configured: true, gdprApplies: true } }), { allowed: true, personalised: 'google' })
  assert.deepEqual(adConsentGate({ consent: { ...consent, gpc: true }, cmp: { configured: true, gdprApplies: true } }), { allowed: false, reason: 'gpc_opt_out' })
  assert.deepEqual(adConsentGate({ consent, cmp: { configured: true, gdprApplies: false, usPrivacy: 'not_applicable' } }), { allowed: true, personalised: true })
})

test('Phase 5: European consent accepted or rejected is Google\'s decision in TCF regions', () => {
  // Rejected or accepted, WSF only defers to Google's TC string (Google serves
  // according to it); WSF's own Marketing toggle does not override it.
  for (const marketing of [true, false]) {
    assert.deepEqual(adConsentGate({ consent: { decided: true, marketing, gpc: false }, cmp: { configured: true, gdprApplies: true, usPrivacy: 'not_applicable' } }),
      { allowed: true, personalised: 'google' })
  }
})

test('Phase 5: gdprApplies false is NOT permission; the US state answer must be known and positive', () => {
  const consent = { decided: true, marketing: true, gpc: false }
  const cmp = (usPrivacy) => ({ configured: true, gdprApplies: false, usPrivacy })
  assert.deepEqual(adConsentGate({ consent, cmp: cmp('pending') }), { allowed: false, reason: 'us_privacy_pending' })
  assert.deepEqual(adConsentGate({ consent, cmp: cmp('unavailable') }), { allowed: false, reason: 'us_privacy_unavailable' })
  assert.deepEqual(adConsentGate({ consent, cmp: cmp(undefined) }), { allowed: false, reason: 'us_privacy_unavailable' })
  assert.deepEqual(adConsentGate({ consent, cmp: cmp('bogus') }), { allowed: false, reason: 'us_privacy_unavailable' })
  assert.deepEqual(adConsentGate({ consent, cmp: cmp('opted_out') }), { allowed: false, reason: 'us_opt_out' })
  assert.deepEqual(adConsentGate({ consent, cmp: cmp('not_opted_out') }), { allowed: true, personalised: true })
  // A US opt-out wins even over Marketing granted; Marketing off wins over "not opted out".
  assert.deepEqual(adConsentGate({ consent: { ...consent, marketing: false }, cmp: cmp('not_opted_out') }), { allowed: false, reason: 'marketing_declined' })
  assert.deepEqual(adConsentGate({ consent: { ...consent, gpc: true }, cmp: cmp('not_opted_out') }), { allowed: false, reason: 'gpc_opt_out' })
})

test('Phase 5: no gate result asks WSF for non-personalised or restricted ads', () => {
  const values = []
  for (const decided of [true, false]) for (const marketing of [true, false]) for (const gpc of [true, false])
    for (const configured of [true, false]) for (const gdprApplies of [true, false, undefined])
      for (const usPrivacy of ['pending', 'unavailable', 'not_applicable', 'not_opted_out', 'opted_out'])
        for (const failed of [true, false]) {
          const g = adConsentGate({ consent: { decided, marketing, gpc }, cmp: { configured, gdprApplies, usPrivacy, failed } })
          if (g.allowed) values.push(g.personalised)
          if (g.allowed && gpc) assert.fail('GPC must never allow advertising')
          if (g.allowed && usPrivacy === 'opted_out' && gdprApplies !== true && configured) assert.fail('US opt-out must withhold advertising')
        }
  assert.deepEqual([...new Set(values)].sort(), [true, 'google'].sort())
})

// --- Decision while loading -------------------------------------------------------------------

const base = { active: true, sessionChecked: true, safeLocation: true, viewer: 'anon', foreignSignIn: false }
const ready = (decision) => ({ status: 'ready', decision, at: 0 })

test('nothing is shown before the server has answered for this viewer', () => {
  assert.equal(resolveAdDecision({ ...base, active: false, entry: ready(ELIGIBLE) }).reason, 'advertising_off')
  assert.equal(resolveAdDecision({ ...base, safeLocation: false, entry: ready(ELIGIBLE) }).reason, 'page_excluded')
  assert.equal(resolveAdDecision({ ...base, sessionChecked: false, entry: ready(ELIGIBLE) }).reason, 'session_pending')
  assert.equal(resolveAdDecision({ ...base, entry: undefined }).reason, 'loading')
  assert.equal(resolveAdDecision({ ...base, entry: { status: 'loading' } }).reason, 'loading')
  assert.equal(resolveAdDecision({ ...base, foreignSignIn: true, entry: ready(ELIGIBLE) }).reason, 'viewer_unresolved')
  assert.equal(resolveAdDecision({ ...base, entry: ready(MEMBER) }).eligible, false)
  assert.equal(resolveAdDecision({ ...base, entry: ready({ eligible: 'yes' }) }).eligible, false)
  assert.equal(resolveAdDecision({ ...base, entry: ready(ELIGIBLE) }).eligible, true)
  // A signed-in tab is unaffected by another tab's sign-in.
  assert.equal(resolveAdDecision({ ...base, viewer: 'u:5', foreignSignIn: true, entry: ready(MEMBER) }).reason, 'ad_free_member')
})

test('viewer keys never encode membership', () => {
  assert.equal(viewerKey(null), 'anon')
  assert.equal(viewerKey(undefined), 'anon')
  assert.equal(viewerKey(42), 'u:42')
})

// --- Store ------------------------------------------------------------------------------------

test('one request per viewer and page; answers are per viewer', async () => {
  const calls = []
  const store = createAdEligibilityStore({ fetcher: async (p) => (calls.push(p), p.slug === 'm' ? MEMBER : ELIGIBLE) })
  await Promise.all([store.request(page()), store.request(page()), store.request(page())])
  assert.equal(calls.length, 1)
  assert.deepEqual(store.get(store.keyOf(page())).decision, ELIGIBLE)
  await store.request(page('u:1'))
  assert.equal(calls.length, 2) // a sign-in is a different viewer
  assert.equal(store.get(store.keyOf(page('u:2'))), undefined)
})

test('answers expire; failures are retried sooner and mean no advertising', async () => {
  let clock = 0
  let fail = true
  const calls = []
  const store = createAdEligibilityStore({ now: () => clock, fetcher: async () => {
    calls.push(clock)
    if (fail) throw new Error('fictional outage')
    return ELIGIBLE
  } })
  await store.request(page())
  assert.deepEqual(store.get(store.keyOf(page())).decision, { eligible: false, reason: 'network_error' })
  await store.request(page())
  assert.equal(calls.length, 1)
  clock += FAILURE_TTL_MS
  fail = false
  await store.request(page())
  assert.equal(calls.length, 2)
  assert.equal(store.get(store.keyOf(page())).decision.eligible, true)
  clock += ANSWER_TTL_MS - 1
  await store.request(page())
  assert.equal(calls.length, 2)
  clock += 1
  await store.request(page())
  assert.equal(calls.length, 3)
})

test('an answer started before an invalidation is discarded', async () => {
  const gate = deferred()
  const store = createAdEligibilityStore({ fetcher: () => gate.promise })
  const pending = store.request(page('u:1'))
  store.invalidate() // e.g. membership activated meanwhile
  gate.resolve(ELIGIBLE)
  await pending
  assert.equal(store.get(store.keyOf(page('u:1'))), undefined)
})

test('malformed server answers mean no advertising', async () => {
  for (const raw of [null, 'yes', { eligible: 1 }, { reason: 'eligible' }]) {
    const store = createAdEligibilityStore({ fetcher: async () => raw })
    await store.request(page())
    assert.equal(store.get(store.keyOf(page())).decision.eligible, false)
  }
})

test('listeners hear loading and the answer', async () => {
  const store = createAdEligibilityStore({ fetcher: async () => ELIGIBLE })
  let heard = 0
  const off = store.subscribe(() => heard++)
  await store.request(page())
  assert.ok(heard >= 2)
  off()
  store.invalidate()
  assert.ok(heard >= 2)
})

// --- Tabs -------------------------------------------------------------------------------------

function fakeChannelPair() {
  const a = { posted: [], postMessage(m) { this.posted.push(m); b.onmessage?.({ data: m }) } }
  const b = { posted: [], postMessage(m) { this.posted.push(m); a.onmessage?.({ data: m }) } }
  return [a, b]
}

test('sign-in in one tab: others drop answers; an anonymous tab shows nothing', async () => {
  const [chA, chB] = fakeChannelPair()
  const storeA = createAdEligibilityStore({ fetcher: async () => MEMBER })
  const storeB = createAdEligibilityStore({ fetcher: async () => ELIGIBLE })
  const syncA = createAdTabSync({ store: storeA, channel: chA })
  const syncB = createAdTabSync({ store: storeB, channel: chB })
  await storeB.request(page())
  assert.equal(storeB.get(storeB.keyOf(page())).decision.eligible, true)
  syncA.announce('signed-in')
  assert.equal(storeB.get(storeB.keyOf(page())), undefined)
  assert.equal(syncB.foreignSignIn, true)
  assert.equal(resolveAdDecision({ ...base, foreignSignIn: syncB.foreignSignIn, entry: ready(ELIGIBLE) }).eligible, false)
  syncB.ownSessionChanged('u:9') // tab B restored its own session
  assert.equal(syncB.foreignSignIn, false)
})

test('sign-out and membership changes invalidate other tabs', async () => {
  const [chA, chB] = fakeChannelPair()
  const storeB = createAdEligibilityStore({ fetcher: async () => MEMBER })
  const syncA = createAdTabSync({ store: createAdEligibilityStore({ fetcher: async () => ELIGIBLE }), channel: chA })
  createAdTabSync({ store: storeB, channel: chB })
  for (const type of ['signed-out', 'membership-changed']) {
    await storeB.request(page('u:3'))
    assert.ok(storeB.get(storeB.keyOf(page('u:3'))))
    syncA.announce(type)
    assert.equal(storeB.get(storeB.keyOf(page('u:3'))), undefined, type)
  }
})

test('no BroadcastChannel (old browser): still invalidates locally', () => {
  const store = createAdEligibilityStore({ fetcher: async () => ELIGIBLE })
  const sync = createAdTabSync({ store, channel: null })
  store.request(page())
  sync.announce('membership-changed')
  assert.equal(store.get(store.keyOf(page())), undefined)
})

// --- Where advertising code may live (Phase 4) ------------------------------------------------

const SRC = new URL('..', import.meta.url).pathname
const AD_CODE = /googlesyndication|adsbygoogle|doubleclick|pagead|adservice\.google|googletagservices|<ins\b|createElement\(['"]script/

test('eligibility code loads no script and names no ad host', () => {
  for (const f of ['utils/adEligibility.js', 'api/ads.js', 'hooks/useAdEligibility.js', 'components/ads/AdSessionSync.jsx']) {
    assert.doesNotMatch(readFileSync(`${SRC}${f}`, 'utf8'), AD_CODE, f)
  }
})

test('Google ad code lives in exactly two files, behind every Phase 3 gate', () => {
  const GOOGLE_AD = /googlesyndication|adsbygoogle|doubleclick|pagead|adservice\.google|googletagservices|<ins\b/
  const holders = []
  const walk = (dir) => readdirSync(dir, { withFileTypes: true }).forEach((d) => {
    const p = `${dir}/${d.name}`
    if (d.isDirectory()) walk(p)
    else if (/\.jsx?$/.test(d.name) && !d.name.includes('.test.') && GOOGLE_AD.test(readFileSync(p, 'utf8'))) holders.push(p.slice(SRC.length).replace(/^\//, ''))
  })
  walk(SRC.replace(/\/$/, ''))
  assert.deepEqual(holders.sort(), ['components/ads/AdPlacement.jsx', 'utils/adsense.js'])
  // The script URL is defined once; the <ins> is Google's documented unit.
  const adsense = readFileSync(`${SRC}utils/adsense.js`, 'utf8')
  assert.equal(adsense.match(/googlesyndication/g).length, 1)
  assert.doesNotMatch(adsense, /ca-pub-[0-9]{16}['"]/) // never a hardcoded publisher ID
  const placement = readFileSync(`${SRC}components/ads/AdPlacement.jsx`, 'utf8')
  assert.match(placement, /const decision = useAdEligibility\(kind, slug\)/)
  assert.match(placement, /const gate = adConsentGate\(/)
  // Phase 5: the US state answer is part of the gate and of the re-render key,
  // and any non-positive consent after Google's script started halts requests.
  assert.match(placement, /usPrivacy: googleCmp\?\.usPrivacy/)
  assert.match(placement, /cmp\?\.gdprApplies, cmp\?\.usPrivacy\]\.join/)
  assert.match(placement, /const consentGone = !gate\.allowed\n/)
  assert.match(placement, /resolveAdRender\(\{ config, decision, gate, slot, preview, runtime, siteStatus \}\)/)
  assert.match(placement, /if \(!result\.render\) return null/)
  assert.match(placement, /aria-label="Advertisement"/)
  assert.doesNotMatch(placement, /setInterval|setTimeout|location\.reload|\.click\(/)
})

test('only the article page places advertising: two in-article units and the desktop sidebar', () => {
  const users = []
  const walk = (dir) => readdirSync(dir, { withFileTypes: true }).forEach((d) => {
    const p = `${dir}/${d.name}`
    if (d.isDirectory()) walk(p)
    else if (/\.jsx?$/.test(d.name) && !d.name.includes('.test.') && /<AdPlacement\b/.test(readFileSync(p, 'utf8'))) users.push(p.slice(SRC.length))
  })
  walk(SRC.replace(/\/$/, ''))
  assert.deepEqual(users.map((u) => u.replace(/^\//, '')), ['pages/ArticlePage.jsx'])
  const article = readFileSync(`${SRC}pages/ArticlePage.jsx`, 'utf8')
  const slots = [...article.matchAll(/<AdPlacement kind="article" slug=\{article\.slug\} slot="(\w+)" \/>/g)].map((m) => m[1])
  assert.deepEqual(slots, ['inArticle1', 'inArticle2', 'sidebar'])
  assert.match(article, /if \(i === adPlan\.inArticle1\) return <AdPlacement/)
  assert.match(article, /const sidebarAd = hasSidebarContent && wideScreen && advertisingActive/)
  assert.match(article, /useMediaQuery\('\(min-width: 1280px\)'\)/)
  // The sidebar unit is in its own grid row, never inside the sticky aside.
  const aside = article.slice(article.indexOf('lg:sticky lg:top-28'), article.indexOf('</aside>'))
  assert.doesNotMatch(aside, /AdPlacement/)
})

test('the legacy "ad" content block draws no placeholder box', () => {
  const content = readFileSync(`${SRC}components/article/ArticleContent.jsx`, 'utf8')
  assert.match(content, /function AdSlot\(\) \{\n  return null\n\}/)
  assert.doesNotMatch(content, /Advertisement —/)
})

test('membership changes reach the eligibility cache', () => {
  const circle = readFileSync(`${SRC}api/circle.js`, 'utf8')
  assert.match(circle, /if \(data\?\.membershipActivated\) notifyAdViewerChanged\(\)/)
  assert.match(circle, /seen !== lastSeenAccess\) notifyAdViewerChanged\(\)/)
  const ads = readFileSync(`${SRC}api/ads.js`, 'utf8')
  assert.match(ads, /suppressAuthRedirect: true/)
})

test('Studio: "No advertising on this story" is loaded, saved and limited to publishers', () => {
  const editor = readFileSync(`${SRC}pages/admin/AdminArticleEditor.jsx`, 'utf8')
  assert.match(editor, /adsExcluded: false,/) // new story: off
  assert.match(editor, /adsExcluded: !!article\.adsExcluded,/)
  assert.match(editor, /adsExcluded: !!form\.adsExcluded,/)
  assert.match(editor, /hasPermission\(s\.auth\.user, 'articles\.manage', 'articles\.publish'\)/)
  assert.match(editor, /disabled=\{!canSetAds\}/)
  assert.match(editor, /No advertising on this story/)
  const api = readFileSync(`${SRC}api/articles.js`, 'utf8')
  assert.match(api, /adsExcluded: a\.ads_excluded === true,/)
})
