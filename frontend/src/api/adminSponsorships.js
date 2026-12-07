import { apiClient } from './client'

// Batch D6b: Studio programme sponsorships (backend app/api/v1/admin_sponsorships.py).
export async function fetchSponsorships(params = {}) {
  const clean = Object.fromEntries(Object.entries(params).filter(([, v]) => v !== '' && v != null))
  const { data } = await apiClient.get('/admin/sponsorships', { params: clean })
  return data || []
}
export async function createSponsorship(body) {
  const { data } = await apiClient.post('/admin/sponsorships', body)
  return data
}
export async function updateSponsorship(id, body) {
  const { data } = await apiClient.patch(`/admin/sponsorships/${id}`, body)
  return data
}
export async function deleteSponsorship(id) {
  const { data } = await apiClient.delete(`/admin/sponsorships/${id}`)
  return data
}
export async function changeSponsorshipStatus(id, status, reason) {
  const { data } = await apiClient.post(`/admin/sponsorships/${id}/status`, { status, reason })
  return data
}
export async function fetchSponsorshipReport(id) {
  const { data } = await apiClient.get(`/admin/sponsorships/${id}/report`)
  return data
}
