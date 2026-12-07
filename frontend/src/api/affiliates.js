import { apiClient } from './client'

// Batch D6a: affiliates (backend app/api/v1/affiliates.py).

// --- public ---------------------------------------------------------------------------------------
export async function checkReferral(code) {
  const { data } = await apiClient.get(`/referrals/${encodeURIComponent(code)}`, { suppressAuthRedirect: true })
  return data
}

export async function recordReferralVisit(code) {
  await apiClient.post('/referrals/visit', { code }, { suppressAuthRedirect: true })
}

// --- the signed-in affiliate ------------------------------------------------------------------------
export async function fetchAffiliateMe() {
  const { data } = await apiClient.get('/affiliate/me')
  return data
}

export async function applyAsAffiliate(body) {
  const { data } = await apiClient.post('/affiliate/apply', body)
  return data
}

export async function makeReferralLink(body) {
  const { data } = await apiClient.post('/affiliate/links', body)
  return data
}

export async function fetchAffiliateConversions(params = {}) {
  const { data } = await apiClient.get('/affiliate/conversions', { params })
  return data
}

export async function fetchAffiliateBalances() {
  const { data } = await apiClient.get('/affiliate/balances')
  return data
}

export async function fetchAffiliatePayouts() {
  const { data } = await apiClient.get('/affiliate/payouts')
  return data
}

export async function fetchAffiliateStatements() {
  const { data } = await apiClient.get('/affiliate/statements')
  return data
}

export async function downloadAffiliateStatement(id) {
  const response = await apiClient.get(`/affiliate/statements/${id}`, { params: { format: 'csv' }, responseType: 'blob' })
  return response.data
}

// --- Studio ---------------------------------------------------------------------------------------
export async function fetchAffiliates(params = {}) {
  const { data } = await apiClient.get('/admin/affiliates', { params })
  return data
}

export async function createAffiliate(body) {
  const { data } = await apiClient.post('/admin/affiliates', body)
  return data
}

export async function fetchAffiliate(id) {
  const { data } = await apiClient.get(`/admin/affiliates/${id}`)
  return data
}

export async function updateAffiliate(id, body) {
  const { data } = await apiClient.patch(`/admin/affiliates/${id}`, body)
  return data
}

export async function changeAffiliateStatus(id, status, reason) {
  const { data } = await apiClient.post(`/admin/affiliates/${id}/status`, { status, reason })
  return data
}

export async function createAffiliateAgreement(id, body) {
  const { data } = await apiClient.post(`/admin/affiliates/${id}/agreements`, body)
  return data
}

export async function updateAffiliateAgreement(agreementId, body) {
  const { data } = await apiClient.patch(`/admin/affiliates/agreements/${agreementId}`, body)
  return data
}

export async function activateAffiliateAgreement(agreementId) {
  const { data } = await apiClient.post(`/admin/affiliates/agreements/${agreementId}/activate`)
  return data
}

export async function endAffiliateAgreement(agreementId, reason) {
  const { data } = await apiClient.post(`/admin/affiliates/agreements/${agreementId}/end`, { reason })
  return data
}

export async function createAffiliateCode(id, code) {
  const { data } = await apiClient.post(`/admin/affiliates/${id}/codes`, code ? { code } : {})
  return data
}

export async function retireAffiliateCode(codeId) {
  const { data } = await apiClient.post(`/admin/affiliates/codes/${codeId}/retire`)
  return data
}

export async function fetchAffiliateConversionsAdmin(params = {}) {
  const { data } = await apiClient.get('/admin/affiliates/conversions', { params })
  return data
}

export async function reviewAffiliateConversion(id, action, note) {
  const { data } = await apiClient.post(`/admin/affiliates/conversions/${id}/review`, { action, note })
  return data
}

export async function fetchAffiliateReport() {
  const { data } = await apiClient.get('/admin/affiliates/report')
  return data
}

export async function fetchAffiliateSettings() {
  const { data } = await apiClient.get('/admin/affiliates/settings')
  return data
}

export async function saveAffiliateSettings(disclosure) {
  const { data } = await apiClient.put('/admin/affiliates/settings', { disclosure })
  return data
}
