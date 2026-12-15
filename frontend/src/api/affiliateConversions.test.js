// Regression guard: /admin/affiliates crashed ("e.map is not a function") because the paginated
// conversions endpoints are unwrapped by apiClient to { items, pagination }, while the Studio
// Conversions table and the affiliate dashboard render an array.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const src = readFileSync(new URL('./affiliates.js', import.meta.url), 'utf8')
const helper = src.match(/export const conversionItems = (\(data\) => [^\n]+)/)
const conversionItems = eval(helper[1])

test('conversionItems returns the list for paginated, plain and empty responses', () => {
  const items = [{ id: 1 }, { id: 2 }]
  assert.deepEqual(conversionItems({ items, pagination: { page: 1, totalItems: 2 } }), items)
  assert.deepEqual(conversionItems({ items: [], pagination: { page: 1, totalItems: 0 } }), [])
  assert.deepEqual(conversionItems(items), items)
  assert.deepEqual(conversionItems(undefined), [])
  assert.deepEqual(conversionItems(null), [])
})

test('both conversions fetchers return an array (Studio table and affiliate dashboard)', () => {
  for (const path of ['/affiliate/conversions', '/admin/affiliates/conversions']) {
    const body = src.slice(src.indexOf(`apiClient.get('${path}'`))
    assert.match(body.slice(0, 160), /return conversionItems\(data\)/, path)
  }
})
