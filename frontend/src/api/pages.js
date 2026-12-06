import { apiClient } from './client'
import { mapMediaRef } from '../utils/media'

// Static/legal Pages CMS — no mock-mode branch. Unlike most content types
// here, this admin area is real-data-only (same as Taxonomy's admin
// surface): there's no pre-existing mock/pages.js this stands in for, and
// the public pages that consume fetchPublicPage (AboutPage, ContactPage,
// LegalPage) fall back to nothing but a clean "not available" state if the
// backend has no row for a key yet — never fabricated legal text.

export function mapPagePublic(p) {
  if (!p) return null
  return {
    key: p.key,
    slug: p.slug,
    pageType: p.page_type,
    title: p.title,
    subtitle: p.subtitle,
    content: p.content || [],
    heroMedia: mapMediaRef(p.hero_media),
    seo: p.seo || null,
    effectiveDate: p.effective_date || null,
    lastReviewedOn: p.last_reviewed_on || null, // Hardening C4: date only
  }
}

function mapPageAdmin(p) {
  if (!p) return null
  return {
    id: p.id,
    key: p.key,
    slug: p.slug,
    pageType: p.page_type,
    isSystem: !!p.is_system,
    title: p.title,
    internalName: p.internal_name,
    subtitle: p.subtitle,
    content: p.content || [],
    heroMedia: mapMediaRef(p.hero_media),
    heroMediaId: p.hero_media_id || null,
    seo: p.seo || null,
    status: p.status || 'draft',
    effectiveDate: p.effective_date || null,
    lastReviewedAt: p.last_reviewed_at || null,
    lastReviewedBy: p.last_reviewed_by || null,
    publishedAt: p.published_at || null,
    updatedBy: p.updated_by || null,
    createdAt: p.created_at || null,
    updatedAt: p.updated_at || null,
  }
}

function mapRevision(r) {
  if (!r) return null
  return { id: r.id, note: r.note, createdBy: r.created_by, createdAt: r.created_at, blockCount: r.block_count ?? null, status: r.status ?? null }
}

// Public — GET /pages/public/{key}, published-only. Returns null (not a
// thrown error) on 404 so a page component can render a graceful "not
// available yet" state instead of a raw API error.
export async function fetchPublicPage(key) {
  try {
    return mapPagePublic((await apiClient.get(`/pages/public/${key}`)).data)
  } catch (err) {
    if (err.response?.status === 404) return null
    throw err
  }
}

export async function fetchPagesAdmin(params = {}) {
  const { data } = await apiClient.get('/pages', { params })
  return { ...data, items: data.items.map(mapPageAdmin) }
}

export async function fetchPageAdmin(id) {
  return mapPageAdmin((await apiClient.get(`/pages/${id}`)).data)
}

// Platform hardening (Batch A): editor writes carry the `updatedAt` the
// editor loaded (`expectedUpdatedAt`) so the server can refuse with 409
// edit_conflict instead of overwriting a newer save, and they never
// hard-redirect to /login on an expired session (suppressAuthRedirect): the
// editor keeps the unsaved work on screen and says what happened.
const EDITOR_REQUEST = { suppressAuthRedirect: true, keepSessionOnAuthFailure: true }

export async function createPage(payload) {
  return mapPageAdmin((await apiClient.post('/pages', payload, EDITOR_REQUEST)).data)
}


export async function updatePage(id, payload, expectedUpdatedAt) {
  const body = expectedUpdatedAt ? { ...payload, expectedUpdatedAt } : payload
  return mapPageAdmin((await apiClient.put(`/pages/${id}`, body, EDITOR_REQUEST)).data)
}

export async function setPageStatus(id, status, expectedUpdatedAt) {
  const body = expectedUpdatedAt ? { status, expectedUpdatedAt } : { status }
  return mapPageAdmin((await apiClient.put(`/pages/${id}/status`, body, EDITOR_REQUEST)).data)
}

export async function markPageReviewed(id, note, expectedUpdatedAt) {
  const body = expectedUpdatedAt ? { note, expectedUpdatedAt } : { note }
  return mapPageAdmin((await apiClient.put(`/pages/${id}/review`, body, EDITOR_REQUEST)).data)
}

// Hard delete — the backend rejects this with a 409 for any system page
// (About/Contact/Privacy/Terms/Cookies/Editorial Policy); only an
// admin-created general page can actually be removed this way.
export async function deletePage(id) {
  await apiClient.delete(`/pages/${id}`)
}

export async function fetchPageRevisions(id) {
  const { data } = await apiClient.get(`/pages/${id}/revisions`)
  return data.map(mapRevision)
}

// Batch B: one revision's full content (admin only, this page only), for
// preview, comparison and loading into the editor.
export async function fetchPageRevision(id, revisionId) {
  const { data } = await apiClient.get(`/pages/${id}/revisions/${revisionId}`)
  return {
    ...mapRevision(data),
    data: data.data || {},
    missingMedia: data.missing_media || { hero: false, ogImage: false, blocks: [] },
  }
}
