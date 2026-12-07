import { apiClient } from './client'

// Studio digital orders (backend app/api/v1/admin_purchases.py).
export async function fetchDigitalOrders(params = {}) {
  const clean = Object.fromEntries(Object.entries(params).filter(([, v]) => v !== '' && v != null))
  const { data } = await apiClient.get('/admin/commerce/purchases', { params: clean })
  return { items: data?.items || [], pagination: data?.pagination || null }
}
export async function fetchDigitalOrder(reference) {
  const { data } = await apiClient.get(`/admin/commerce/purchases/${encodeURIComponent(reference)}`)
  return data
}
export async function reverifyDigitalOrder(reference) {
  const { data } = await apiClient.post(`/admin/commerce/purchases/${encodeURIComponent(reference)}/reverify`)
  return data
}
export async function resendDigitalOrderAccess(reference) {
  const { data } = await apiClient.post(`/admin/commerce/purchases/${encodeURIComponent(reference)}/resend-access`)
  return data
}
export async function revokeDigitalOrder(reference, status, reason) {
  const { data } = await apiClient.post(`/admin/commerce/purchases/${encodeURIComponent(reference)}/revoke`, { status, reason })
  return data
}
export async function fetchCheckoutSettingsAdmin() {
  const { data } = await apiClient.get('/admin/commerce/checkout-settings')
  return data
}
export async function saveCheckoutSettingsAdmin(payload) {
  const { data } = await apiClient.put('/admin/commerce/checkout-settings', payload)
  return data
}

// Batch D4.6: record a partial refund already made in the Paystack
// dashboard. It is a ledger note only: access is unchanged. The key makes a
// double-submit record it once.
export async function recordPartialRefund(reference, { amountMinor, reason, idempotencyKey, providerReference }) {
  const { data } = await apiClient.post(`/admin/commerce/purchases/${encodeURIComponent(reference)}/partial-refund`,
    { amountMinor, reason, idempotencyKey, providerReference: providerReference || undefined })
  return data
}

// Batch D5: discount codes (finance.view to read, finance.manage to change).
export async function fetchDiscountCodes() {
  const { data } = await apiClient.get('/admin/commerce/discounts')
  return data
}

export async function createDiscountCode(body) {
  const { data } = await apiClient.post('/admin/commerce/discounts', body)
  return data
}

export async function updateDiscountCode(id, body) {
  const { data } = await apiClient.patch(`/admin/commerce/discounts/${id}`, body)
  return data
}

export async function fetchDiscountRedemptions(id) {
  const { data } = await apiClient.get(`/admin/commerce/discounts/${id}/redemptions`)
  return data
}

export async function downloadDiscountCsv(id) {
  const response = await apiClient.get(`/admin/commerce/discounts/${id}/redemptions.csv`, { responseType: 'blob' })
  return response.data
}
