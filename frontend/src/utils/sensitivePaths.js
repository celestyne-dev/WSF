// Pages whose URL may carry a secret (emailed purchase links) or private
// order state. Third-party page views are never sent from them, and a
// secret in the URL fragment is taken out of the address bar before any
// script (analytics, tags, error reporting) can read it.
const SENSITIVE_PREFIXES = ['/purchases/access', '/checkout/', '/recover-purchases', '/reset-password', '/verify-email', '/newsletter/confirm', '/newsletter/unsubscribe', '/account/deletion/cancel']

export function isSensitivePath(pathname) {
  return SENSITIVE_PREFIXES.some((prefix) => (pathname || '').startsWith(prefix))
}

// GA4 page_location without the fragment (never a secret, never a token).
export function trackingUrl(href) {
  return (href || '').split('#')[0]
}

let captured = null

// Called once from main.jsx before React renders: for /purchases/access the
// token travels in the fragment (never sent to the server, logs or
// referrers); keep it in memory and remove it from the URL at once.
export function captureFragmentSecret(win = typeof window !== 'undefined' ? window : null) {
  if (!win?.location?.pathname?.startsWith('/purchases/access')) return
  const value = (win.location.hash || '').replace(/^#/, '')
  if (!value) return
  captured = value
  win.history?.replaceState?.(win.history.state, '', win.location.pathname + win.location.search)
}

export function takeCapturedSecret() {
  return captured
}
