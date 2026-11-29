import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { jobAddressLines } from './jobLocation.js'

test('address lines for on-site/hybrid only, never invented', () => {
  const job = { workMode: 'On-site', streetAddress: '1 Road', city: 'Nairobi', addressRegion: 'Nairobi County', postalCode: '00100', country: { name: 'Kenya' }, additionalLocations: [{ city: 'Mombasa', countryCode: 'KE' }, {}] }
  assert.deepEqual(jobAddressLines(job), ['1 Road, Nairobi, Nairobi County, 00100, Kenya', 'Mombasa, KE'])
  assert.deepEqual(jobAddressLines({ ...job, workMode: 'Remote' }), [])
  assert.deepEqual(jobAddressLines({ workMode: 'Hybrid', city: 'Lagos', additionalLocations: [] }), [])
})

test('JobDetailPage renders the backend JSON-LD verbatim (no client-side builder)', () => {
  const src = readFileSync(new URL('../pages/JobDetailPage.jsx', import.meta.url), 'utf8')
  assert.match(src, /JSON\.stringify\(job\.structuredData\)/)
  assert.doesNotMatch(src, /'@type': 'JobPosting'/)
})
