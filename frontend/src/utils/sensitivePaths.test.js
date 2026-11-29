import { test } from 'node:test'
import assert from 'node:assert/strict'
import { captureFragmentSecret, isSensitivePath, takeCapturedSecret, trackingUrl } from './sensitivePaths.js'

test('checkout, access and recovery pages are sensitive', () => {
  for (const p of ['/purchases/access', '/checkout/complete', '/checkout/resources/x', '/recover-purchases', '/reset-password'])
    assert.equal(isSensitivePath(p), true, p)
  assert.equal(isSensitivePath('/resources/x'), false)
})

test('tracking URLs never include the fragment', () => {
  assert.equal(trackingUrl('https://wsf.example/purchases/access#secret'), 'https://wsf.example/purchases/access')
})

test('the emailed token is taken from the fragment and removed from the URL', () => {
  const calls = []
  const win = { location: { pathname: '/purchases/access', search: '', hash: '#tok123' },
    history: { state: null, replaceState: (...a) => calls.push(a) } }
  captureFragmentSecret(win)
  assert.equal(takeCapturedSecret(), 'tok123')
  assert.equal(calls[0][2], '/purchases/access')
})
