import { apiClient } from './client'
import { currentReferral } from '../utils/referral.js'

// Guest checkout and purchase access (backend app/api/v1/checkout.py).
// Prices, amounts and entitlement are always decided by the server; the
// browser only sends who is buying and which of the item's own currencies.
const withCookie = { withCredentials: true, suppressAuthRedirect: true }

export async function fetchCheckoutSettings() {
  const { data } = await apiClient.get('/checkout/settings')
  return data
}

export async function startGuestCheckout(slug, form) {
  const { data } = await apiClient.post(`/checkout/resources/${encodeURIComponent(slug)}`, {
    email: form.email.trim(),
    name: form.name.trim() || undefined,
    currency: form.currency || undefined,
    termsAccepted: !!form.termsAccepted,
    ageConfirmed: !!form.ageConfirmed,
    newsletterOptIn: !!form.newsletterOptIn,
    discountCode: form.discountCode || undefined,
    referral: currentReferral() || undefined,
  }, withCookie)
  return { reference: data.reference, authorizationUrl: data.authorizationUrl }
}

// Courses: signed in -> account checkout; not signed in -> purchase-first
// (when the course allows it). Server decides price and eligibility.
export async function startCourseCheckout(slug, form = null, { discountCode } = {}) {
  const body = form ? {
    email: form.email.trim(), name: form.name.trim() || undefined, currency: form.currency || undefined,
    termsAccepted: !!form.termsAccepted, ageConfirmed: !!form.ageConfirmed, newsletterOptIn: !!form.newsletterOptIn,
    discountCode: form.discountCode || undefined, referral: currentReferral() || undefined,
  } : { discountCode: discountCode || undefined, referral: currentReferral() || undefined }
  const { data } = await apiClient.post(`/checkout/courses/${encodeURIComponent(slug)}`, body, withCookie)
  return { reference: data.reference, authorizationUrl: data.authorizationUrl }
}

// Batch D4: a course bundle (a Shop product). Same pipeline as a course.
// acknowledgeOwned: the buyer confirmed they already have some of the
// courses (the bundle price is unchanged; no proration).
export async function startBundleCheckout(slug, { form = null, currency, acknowledgeOwned = false, discountCode } = {}) {
  const body = form ? {
    email: form.email.trim(), name: form.name.trim() || undefined, currency: currency || form.currency || undefined,
    termsAccepted: !!form.termsAccepted, ageConfirmed: !!form.ageConfirmed, newsletterOptIn: !!form.newsletterOptIn,
    discountCode: form.discountCode || undefined, referral: currentReferral() || undefined,
  } : {
    currency: currency || undefined, discountCode: discountCode || undefined, referral: currentReferral() || undefined,
    ...(acknowledgeOwned ? { acknowledgeOwned: true } : {}),
  }
  const { data } = await apiClient.post(`/checkout/bundles/${encodeURIComponent(slug)}`, body, withCookie)
  return { reference: data.reference, authorizationUrl: data.authorizationUrl }
}

export async function fetchGuestPayment(reference) {
  const { data } = await apiClient.get(`/checkout/payments/${encodeURIComponent(reference)}`, withCookie)
  return data
}

export async function guestDownload(reference) {
  const { data } = await apiClient.post(`/checkout/payments/${encodeURIComponent(reference)}/download`, null, withCookie)
  return data.downloadUrl
}

export async function requestPurchaseRecovery(email) {
  const response = await apiClient.post('/purchases/recover', { email: email.trim() })
  return response
}

// The emailed token is sent in the request body, never in a URL (no logs,
// no referrers, no analytics).
export async function fetchPurchaseAccess(token) {
  const { data } = await apiClient.post('/purchases/access', { token }, { suppressAuthRedirect: true })
  return data
}

export async function accessDownload(token, orderNumber) {
  const { data } = await apiClient.post('/purchases/access/download', { token, orderNumber })
  return data.downloadUrl
}

export async function claimPurchases(token) {
  const { data } = await apiClient.post('/purchases/claim', { token })
  return data
}

export async function fetchMyPurchases() {
  const { data } = await apiClient.get('/purchases/mine')
  return data || []
}

export async function myPurchaseDownload(orderNumber) {
  const { data } = await apiClient.post(`/purchases/mine/${encodeURIComponent(orderNumber)}/download`)
  return data.downloadUrl
}

// Batch D5: preview a discount code (advisory; checkout re-checks it and
// only the server's result is charged). kind: resource | course | bundle.
export async function quoteDiscount({ kind, slug, currency, code }) {
  const { data } = await apiClient.post('/checkout/discount-quote', { kind, slug, currency: currency || undefined, code },
    withCookie)
  return data
}
