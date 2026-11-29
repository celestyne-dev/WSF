import { test } from 'node:test'
import assert from 'node:assert/strict'
import { productPurchaseAction } from './productPurchase.js'

test('external purchase links are unchanged', () => {
  assert.deepEqual(productPurchaseAction({ destination: 'external', url: 'https://x.example' }),
    { kind: 'external', href: 'https://x.example', label: 'Buy now' })
})

test('internal resource and course checkout, guest vs signed in', () => {
  const r = { destination: 'resource', targetSlug: 'kit', guestCheckout: true, prices: [{ currency: 'KES', formatted: 'KES 1,500.00' }], defaultCurrency: 'KES' }
  assert.equal(productPurchaseAction(r).to, '/checkout/resources/kit')
  assert.equal(productPurchaseAction(r, { signedIn: true }).to, '/resources/kit')
  assert.equal(productPurchaseAction(r).label, 'Buy now — KES 1,500.00')
  const c = { destination: 'course', targetSlug: 'lead', guestCheckout: false, formatted: 'KES 4,900.00' }
  assert.equal(productPurchaseAction(c).to, '/learning/lead')
})

test('not sold online or unavailable shows no button', () => {
  assert.equal(productPurchaseAction({ destination: 'none' }), null)
  assert.equal(productPurchaseAction({ destination: 'external', url: 'x' }, { available: false }), null)
})
