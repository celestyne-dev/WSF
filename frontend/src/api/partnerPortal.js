import { apiClient } from './client'
import { mapLearningProgram, toCurriculumPayload } from './learning'
import { mapMedia } from './media'

// Batch D3: the learning-partner portal (backend app/api/v1/partner_portal.py).
// Every route names the partner and is checked server-side against the
// signed-in member's own organization and role; the UI only hides what the
// server would refuse anyway. Amounts arrive formatted by the server.
const EDITOR_REQUEST = { suppressAuthRedirect: true, keepSessionOnAuthFailure: true }
const base = (pid) => `/partner/partners/${pid}`

export const fetchMyPartners = async () => (await apiClient.get('/partner/partners')).data || []
export const fetchPartnerOverview = async (pid) => (await apiClient.get(`${base(pid)}/overview`)).data
export const fetchPartnerReports = async (pid) => (await apiClient.get(`${base(pid)}/reports`)).data
export const fetchPartnerOrganization = async (pid) => (await apiClient.get(`${base(pid)}/organization`)).data
export const fetchPartnerBalances = async (pid) => (await apiClient.get(`${base(pid)}/balances`)).data || []
export const fetchPartnerPayouts = async (pid) => (await apiClient.get(`${base(pid)}/payouts`)).data || []
export const fetchPartnerStatements = async (pid) => (await apiClient.get(`${base(pid)}/statements`)).data || []
export const fetchPartnerStatement = async (pid, id) => (await apiClient.get(`${base(pid)}/statements/${id}`)).data

export async function downloadPartnerStatementCsv(pid, statement) {
  const res = await apiClient.get(`${base(pid)}/statements/${statement.id}`, { params: { format: 'csv' }, responseType: 'blob' })
  const url = URL.createObjectURL(res.data)
  const a = document.createElement('a')
  a.href = url
  a.download = `statement-${statement.currency}-${statement.period}.csv`
  a.click()
  URL.revokeObjectURL(url)
}

export const fetchPartnerPrograms = async (pid) => (await apiClient.get(`${base(pid)}/programs`)).data || []

export async function fetchPartnerProgram(pid, id) {
  const data = (await apiClient.get(`${base(pid)}/programs/${id}`)).data
  return { ...mapLearningProgram(data), reviewStatus: data.reviewStatus }
}

export async function createPartnerProgram(pid, payload) {
  const data = (await apiClient.post(`${base(pid)}/programs`, payload, EDITOR_REQUEST)).data
  return { ...mapLearningProgram(data), reviewStatus: data.reviewStatus }
}

export async function updatePartnerProgram(pid, id, payload, expectedUpdatedAt) {
  const body = { ...payload, ...(expectedUpdatedAt ? { expectedUpdatedAt } : {}) }
  const data = (await apiClient.patch(`${base(pid)}/programs/${id}`, body, EDITOR_REQUEST)).data
  return { ...mapLearningProgram(data), reviewStatus: data.reviewStatus }
}

export async function savePartnerCurriculum(pid, id, modules, options = {}) {
  const data = (await apiClient.put(`${base(pid)}/programs/${id}/curriculum`, toCurriculumPayload(modules, options), EDITOR_REQUEST)).data
  return { ...mapLearningProgram(data), reviewStatus: data.reviewStatus }
}

export async function importPartnerProgram(pid, document) {
  return (await apiClient.post(`${base(pid)}/programs/import`, { document }, EDITOR_REQUEST)).data
}

export const fetchPartnerReview = async (pid, id) => (await apiClient.get(`${base(pid)}/programs/${id}/review`)).data
export const submitPartnerProgram = async (pid, id, notes) =>
  (await apiClient.post(`${base(pid)}/programs/${id}/review/submit`, { notes: notes || undefined })).data
export const withdrawPartnerProgram = async (pid, id) =>
  (await apiClient.post(`${base(pid)}/programs/${id}/review/withdraw`, {})).data

export const fetchPartnerMaterials = async (pid, id) => (await apiClient.get(`${base(pid)}/programs/${id}/materials`)).data || []
export async function uploadPartnerMaterial(pid, id, file, title) {
  const form = new FormData()
  form.append('title', title || '')
  form.append('file', file)
  return (await apiClient.post(`${base(pid)}/programs/${id}/materials`, form)).data
}

// The organization's own uploads only. Filtered and paged in the browser:
// a partner library is small (the server returns at most 200).
export async function fetchPartnerMedia(pid, { q, page = 1, pageSize = 24 } = {}) {
  const all = ((await apiClient.get(`${base(pid)}/media`)).data || []).map(mapMedia)
  const needle = (q || '').toLowerCase()
  const hits = needle ? all.filter((m) => [m.originalFilename, m.altText].filter(Boolean).some((s) => s.toLowerCase().includes(needle))) : all
  const start = (page - 1) * pageSize
  return { items: hits.slice(start, start + pageSize), pagination: { page, pageSize, total: hits.length, totalPages: Math.max(1, Math.ceil(hits.length / pageSize)) } }
}

export async function uploadPartnerMedia(pid, file, metadata = {}) {
  const form = new FormData()
  form.append('file', file)
  if (metadata.altText) form.append('alt_text', metadata.altText)
  return mapMedia((await apiClient.post(`${base(pid)}/media`, form)).data)
}

// D3c: display title only; the file, its id and lesson placements are kept.
export async function renamePartnerMaterial(pid, id, materialId, title) {
  return (await apiClient.patch(`${base(pid)}/programs/${id}/materials/${materialId}`, { title })).data
}

// Refused (409 in_use) while a lesson still places the material.
export async function deletePartnerMaterial(pid, id, materialId) {
  return (await apiClient.delete(`${base(pid)}/programs/${id}/materials/${materialId}`)).data
}

// Alt text and caption of the organization's own upload.
export async function updatePartnerMedia(pid, mediaId, { altText, caption }) {
  return mapMedia((await apiClient.patch(`${base(pid)}/media/${mediaId}`, { altText, caption })).data)
}

// Refused (409 media_in_use) while anything uses the image.
export async function deletePartnerMedia(pid, mediaId) {
  return (await apiClient.delete(`${base(pid)}/media/${mediaId}`)).data
}
