import { test } from 'node:test'
import assert from 'node:assert/strict'
import { safeHref } from './partnerDisclosure.js'

test('only https links and same-site paths are rendered', () => {
  assert.equal(safeHref('https://partner.example/refunds'), 'https://partner.example/refunds')
  assert.equal(safeHref('/refund-policy'), '/refund-policy')
  for (const bad of ['//evil.example', '/\\evil.example', 'javascript:alert(1)', 'http://x.example', '', null, 42]) {
    assert.equal(safeHref(bad), null, String(bad))
  }
})
