import { apiClient } from './client'

// Studio: learning partners, agreements, activation switches
// (backend app/api/v1/admin_partners.py) and partner finance
// (app/api/v1/admin_finance.py). Every amount arrives with its currency
// and a server-formatted string; the browser never does money arithmetic.
const clean = (params) => Object.fromEntries(Object.entries(params).filter(([, v]) => v !== '' && v != null))

export const errorMessage = (err, fallback = "That didn't work.") => {
  const e = err?.response?.data?.error
  const problems = e?.details?.problems
  if (Array.isArray(problems) && problems.length) return `${e.message} ${problems.join(' ')}`
  return e?.message || fallback
}

export async function fetchPartners(params = {}) {
  const { data } = await apiClient.get('/admin/commerce/partners', { params: clean(params) })
  return data
}
export async function fetchPartner(id) {
  const { data } = await apiClient.get(`/admin/commerce/partners/${id}`)
  return data
}
export async function createPartner(payload) {
  const { data } = await apiClient.post('/admin/commerce/partners', payload)
  return data
}
export async function updatePartner(id, payload, expectedUpdatedAt) {
  const { data } = await apiClient.put(`/admin/commerce/partners/${id}`, { ...payload, expectedUpdatedAt })
  return data
}
export async function changePartnerStatus(id, status, reason) {
  const { data } = await apiClient.post(`/admin/commerce/partners/${id}/status`, { status, reason })
  return data
}
export async function addPartnerMember(id, email, role) {
  const { data } = await apiClient.post(`/admin/commerce/partners/${id}/members`, { email, role })
  return data
}
export async function updatePartnerMember(id, memberId, role) {
  const { data } = await apiClient.put(`/admin/commerce/partners/${id}/members/${memberId}`, { role })
  return data
}
export async function removePartnerMember(id, memberId) {
  const { data } = await apiClient.delete(`/admin/commerce/partners/${id}/members/${memberId}`)
  return data
}
export async function createAgreement(partnerId, payload) {
  const { data } = await apiClient.post(`/admin/commerce/partners/${partnerId}/agreements`, payload)
  return data
}
export async function updateAgreement(id, payload, expectedUpdatedAt) {
  const { data } = await apiClient.put(`/admin/commerce/agreements/${id}`, { ...payload, expectedUpdatedAt })
  return data
}
export async function deleteAgreement(id) {
  const { data } = await apiClient.delete(`/admin/commerce/agreements/${id}`)
  return data
}
export async function agreementAction(id, action, reason) {
  const { data } = await apiClient.post(`/admin/commerce/agreements/${id}/${action}`, reason ? { reason } : {})
  return data
}
export async function fetchActivation() {
  const { data } = await apiClient.get('/admin/commerce/activation')
  return data
}
export async function saveActivation(flags) {
  const { data } = await apiClient.put('/admin/commerce/activation', flags)
  return data
}
export async function fetchProgramReconciliation() {
  const { data } = await apiClient.get('/admin/commerce/reconciliation/programs')
  return data
}
export async function searchOrganizations(search) {
  const { data } = await apiClient.get('/organizations', { params: clean({ query: search, per_page: 20 }) })
  return Array.isArray(data) ? data : data?.items || []
}

// --- finance ---
export async function fetchSales(params = {}) {
  const { data } = await apiClient.get('/admin/finance/sales', { params: clean(params) })
  return data
}
export async function fetchSale(id) {
  const { data } = await apiClient.get(`/admin/finance/sales/${id}`)
  return data
}
export async function saleAction(id, action, payload) {
  const { data } = await apiClient.post(`/admin/finance/sales/${id}/${action}`, payload)
  return data
}
export async function fetchLedger(params = {}) {
  const { data } = await apiClient.get('/admin/finance/ledger', { params: clean(params) })
  return data
}
export async function createAdjustment(payload) {
  const { data } = await apiClient.post('/admin/finance/adjustments', payload)
  return data
}
export async function reverseEntry(id, reason) {
  const { data } = await apiClient.post(`/admin/finance/ledger/${id}/reverse`, { reason })
  return data
}
export async function fetchPartnerBalances(partnerId) {
  const { data } = await apiClient.get(`/admin/finance/partners/${partnerId}/balances`)
  return data
}
export async function fetchPayouts(params = {}) {
  const { data } = await apiClient.get('/admin/finance/payouts', { params: clean(params) })
  return data
}
export async function proposePayout(payload) {
  const { data } = await apiClient.post('/admin/finance/payouts', payload)
  return data
}
export async function payoutAction(id, action, payload = {}) {
  const { data } = await apiClient.post(`/admin/finance/payouts/${id}/${action}`, payload)
  return data
}
export async function previewStatement(params) {
  const { data } = await apiClient.get('/admin/finance/statements/preview', { params: clean(params) })
  return data
}
export async function finalizeStatement(payload) {
  const { data } = await apiClient.post('/admin/finance/statements/finalize', payload)
  return data
}
export async function fetchStatements(params = {}) {
  const { data } = await apiClient.get('/admin/finance/statements', { params: clean(params) })
  return data
}
export async function downloadStatementCsv(params) {
  const res = await apiClient.get('/admin/finance/statements/preview', {
    params: clean({ ...params, format: 'csv' }), responseType: 'blob',
  })
  const url = URL.createObjectURL(res.data)
  const a = document.createElement('a')
  a.href = url
  a.download = `statement-${params.partyId}-${params.currency}-${params.period}.csv`
  a.click()
  URL.revokeObjectURL(url)
}

// Batch D3: staff quality review of partner-authored courses.
export async function fetchPartnerReviews(reviewStatus) {
  const { data } = await apiClient.get('/admin/commerce/reviews', { params: clean({ reviewStatus }) })
  return data || []
}
export async function fetchPartnerReview(id) {
  const { data } = await apiClient.get(`/admin/commerce/reviews/${id}`)
  return data
}
export async function approvePartnerReview(id, notes) {
  const { data } = await apiClient.post(`/admin/commerce/reviews/${id}/approve`, { notes: notes || undefined })
  return data
}
export async function requestPartnerChanges(id, notes) {
  const { data } = await apiClient.post(`/admin/commerce/reviews/${id}/request-changes`, { notes })
  return data
}

// Batch D7: platform commerce report (per currency) and the read-only
// reconciliation check. Neither changes any record.
export async function fetchCommerceReport(params) {
  const { data } = await apiClient.get('/admin/finance/report', { params: clean(params) })
  return data
}
export async function fetchReconciliation() {
  const { data } = await apiClient.get('/admin/finance/reconciliation')
  return data
}
