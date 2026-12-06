// A partner agreement link is shown only if it is https:// or a same-site
// path (never protocol-relative or javascript:). The server enforces the
// same rule; this guards older stored values too.
export function safeHref(url) {
  if (typeof url !== 'string') return null
  if (url.startsWith('https://')) return url
  if (url.startsWith('/') && !url.startsWith('//') && !url.startsWith('/\\')) return url
  return null
}
