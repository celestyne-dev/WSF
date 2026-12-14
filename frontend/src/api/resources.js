import { apiClient, USE_MOCK, STUDIO_EDITOR_REQUEST, withExpectedVersion } from './client'
import { delay, paginate } from './mockUtils'
import { mapMediaRef } from '../utils/media'
import { mapPriceOptions } from './payments'
import { currentReferral } from '../utils/referral.js'

// The mock resources dataset is only needed when VITE_USE_MOCK=true —
// dynamic-imported so a real-mode production build never fetches it.
let _mockResources
async function loadMockResources() {
  if (!_mockResources) _mockResources = await import('../mock/resources')
  return _mockResources
}

function mapResourceImage(img) {
  if (!img) return null
  // mapMediaRef() strips `id` (most callers only ever display media, never
  // resend it) — the gallery editor needs it back to reconstruct
  // galleryMediaIds on save, so it's restored here rather than widening
  // mapMediaRef for every other caller.
  return { id: img.id, position: img.position, media: { ...mapMediaRef(img.media), id: img.media?.id } }
}

export function mapResource(r) {
  if (!r) return null
  const topics = Array.isArray(r.topics) ? r.topics : r.topic ? [r.topic] : []
  return {
    id: r.id,
    slug: r.slug,
    updatedAt: r.updated_at || null,
    name: r.name,
    subtitle: r.subtitle || '',
    shortDescription: r.short_description || r.shortDescription || '',
    description: Array.isArray(r.description) ? r.description : r.description ? [{ type: 'paragraph', text: r.description }] : [],
    coverImage: r.cover_media?.public_url || r.coverImage || null,
    coverMedia: mapMediaRef(r.cover_media) || r.coverMedia || null,
    images: Array.isArray(r.images) ? r.images.map(mapResourceImage) : [],
    type: r.type,
    topics: topics.map((t) => ({ id: t.id, slug: t.slug, name: t.name })),
    topicSlugs: topics.map((t) => t.slug),
    topicSlug: topics[0]?.slug || r.topicSlug || null,
    tags: Array.isArray(r.tags) ? r.tags.map((t) => ({ id: t.id, slug: t.slug, name: t.name })) : [],
    tagSlugs: Array.isArray(r.tags) ? r.tags.map((t) => t.slug) : [],
    author: r.author ? { id: r.author.id, slug: r.author.slug, name: r.author.name } : null,
    authorSlug: r.author?.slug || r.authorSlug || null,
    authorName: r.author_name || r.authorName || r.author?.name || null,
    price: r.price,
    currency: r.currency || 'KES',
    // Checkout Phase 1: multi-currency options (public: enabled + server-
    // formatted + checkout availability; admin: every row).
    prices: mapPriceOptions(r.prices),
    defaultCurrency: r.defaultCurrency || null,
    accessType: r.access_type || r.accessType || 'direct_download',
    isPremium: r.is_premium ?? r.isPremium ?? false,
    isDownloadable: r.is_downloadable ?? r.isDownloadable ?? true,
    isExternal: r.is_external ?? r.isExternal ?? false,
    isFree: r.is_free ?? !r.isPremium,
    requiresEmail: r.requires_email ?? (r.access_type === 'email_gate' || r.accessType === 'email_gate'),
    requiresAccount: r.requires_account ?? r.requiresAccount ?? false,
    // Guest checkout: buy with an email address, no account (premium only).
    guestCheckout: Boolean(r.guest_checkout ?? r.guestCheckout),
    checkoutMode: r.checkout_mode ?? r.checkoutMode ?? 'account',
    requiresCircle: r.requires_circle ?? r.requiresCircle ?? false,
    // "all_members" | "yearly_members" — meaningful only when accessType
    // is circle_only (see backend/app/models/resource.py's
    // CIRCLE_ACCESS_LEVELS). Display/filter metadata only, never itself
    // an authorization check — the same posture as requiresCircle above.
    circleAccessLevel: r.circle_access_level || r.circleAccessLevel || 'all_members',
    // Serialization-only hint from the backend (never itself an
    // authorization) — absent for the staff/admin dump, where it simply
    // doesn't apply. See app/services/resource_access.py.
    viewerCanAccess: r.viewerCanAccess ?? null,
    // Premium only — "purchase", "circle", or null; see
    // app/services/resource_access.py's get_viewer_access_source. Never
    // computed here from Redux membership state — the backend is
    // authoritative for which path (if any) actually grants access.
    viewerAccessSource: r.viewer_access_source ?? r.viewerAccessSource ?? null,
    // Present only in the public-safe payload — the admin/staff dump
    // never includes these (see app/api/v1/resources.py); null here for
    // a staff-authenticated response is expected, not a bug.
    fileUrl: r.file_url || r.fileUrl || null,
    externalUrl: r.external_url || r.externalUrl || null,
    // Admin/staff dump only — never present in the public-safe payload
    // (see app/services/resource_downloads.py). The real circle_only
    // download target is always the short-lived token URL POST /access
    // returns, never this raw path.
    protectedFilePath: r.protected_file_path || r.protectedFilePath || null,
    // Display/download metadata only — absent on a legacy row whose
    // protected_file_path was typed in by hand before this upload flow
    // existed (see backend/app/models/resource.py's column docstring).
    protectedOriginalFilename: r.protected_original_filename || r.protectedOriginalFilename || null,
    fileFormat: r.file_format || r.fileFormat || null,
    fileSize: r.file_size ?? r.fileSize ?? null,
    pageCount: r.page_count ?? r.pageCount ?? null,
    // WSF Career Hub display metadata (public payload) + raw editor fields.
    format: r.format || null,
    estimatedTime: r.estimatedTime || null,
    circleInclusion: r.circleInclusion || null,
    viewerMembershipLabel: r.viewerMembershipLabel || null,
    estimatedTimeValue: r.estimated_time_value ?? r.estimatedTimeValue ?? null,
    estimatedTimeMaxValue: r.estimated_time_max_value ?? r.estimatedTimeMaxValue ?? null,
    estimatedTimeUnit: r.estimated_time_unit ?? r.estimatedTimeUnit ?? null,
    sponsor: r.sponsor ? { id: r.sponsor.id, slug: r.sponsor.slug, name: r.sponsor.name } : null,
    sponsorSlug: r.sponsor?.slug || null,
    sponsored: !!r.sponsored,
    downloadCount: r.download_count ?? r.downloadCount ?? 0,
    featured: !!r.featured,
    status: r.status || 'published',
    publishedDate: r.published_date || r.publishedDate || null,
    seo: r.seo || null,
    linkedProduct: r.linked_product || null,
  }
}

export async function fetchResources(params = {}) {
  if (!USE_MOCK) {
    const { data } = await apiClient.get('/resources', { params })
    return { ...data, items: data.items.map(mapResource) }
  }
  const { resources } = await loadMockResources()
  let results = [...resources]
  if (params.topic) results = results.filter((r) => r.topicSlug === params.topic)
  if (params.type) results = results.filter((r) => r.type === params.type)
  if (params.free === 'true') results = results.filter((r) => !r.isPremium)
  if (params.free === 'false') results = results.filter((r) => r.isPremium)
  if (params.premium === 'free') results = results.filter((r) => !r.isPremium)
  if (params.premium === 'premium') results = results.filter((r) => r.isPremium)
  if (params.featured) results = results.filter((r) => r.featured)
  if (params.q) {
    const q = params.q.toLowerCase()
    results = results.filter((r) => r.name.toLowerCase().includes(q))
  }
  results = results.map(mapResource)
  return delay(paginate(results, params))
}

// `{ publicView: true }` for public pages: without it a signed-in editor gets
// the CMS record (every price row, no checkout availability), which made the
// public page show a currency dropdown and "unavailable online" to admins.
export async function fetchResourceBySlug(slug, { publicView = false } = {}) {
  if (!USE_MOCK) {
    try {
      const { data } = await apiClient.get(`/resources/${slug}`, publicView ? { params: { view: 'public' } } : undefined)
      return mapResource(data)
    } catch (err) {
      if (err.response?.status === 404) return null
      throw err
    }
  }
  const { getResourceBySlug } = await loadMockResources()
  return delay(mapResource(getResourceBySlug(slug)) || null)
}

export async function fetchResourcesFilterOptions() {
  if (!USE_MOCK) {
    const { data } = await apiClient.get('/resources', { params: { pageSize: 100 } })
    const all = data.items.map(mapResource)
    return { types: [...new Set(all.map((r) => r.type))].filter(Boolean) }
  }
  const { resources } = await loadMockResources()
  return delay({ types: [...new Set(resources.map((r) => r.type))] })
}

// Requests access to a resource per its access_type — the sole,
// backend-authoritative download/visit grant for every access type,
// premium included now that purchase entitlement exists (see
// app/services/resource_access.py's check_resource_access). A
// direct/email-gated download or external link returns { url }
// immediately; member_only/circle_only/premium reject with a typed error
// (account_required/purchase_required/...) the caller renders as the
// right call-to-action rather than a generic failure.
export async function requestResourceAccess(slug, payload = {}) {
  const { data } = await apiClient.post(`/resources/${slug}/access`, {
    email: payload.email || undefined,
    firstName: payload.firstName || undefined,
    countryCode: payload.countryCode || undefined,
    newsletterConsent: !!payload.newsletterConsent,
    acquisition: payload.acquisition || undefined,
  })
  return { url: data.url, accessType: data.accessType }
}

// Starts a hosted Paystack checkout for a one-time premium Resource
// purchase — see app/services/resource_payments.py's
// start_resource_checkout. Checkout Phase 1: the only thing sent is which
// of the resource's own price currencies to pay in — amount and customer
// email are always decided server-side, never sent from here.
export async function startResourceCheckout(slug, currency, discountCode) {
  // Batch D6a: an affiliate referral (code + source) may ride along; it
  // never changes the price.
  const referral = currentReferral() || undefined
  const body = currency || discountCode || referral
    ? { currency: currency || undefined, discountCode: discountCode || undefined, referral }
    : undefined
  const { data } = await apiClient.post(`/resources/${encodeURIComponent(slug)}/checkout`, body)
  return { reference: data?.reference, authorizationUrl: data?.authorizationUrl }
}

// The checkout callback page's one source of truth for whether a
// purchase succeeded — see ResourceCheckoutCallbackPage.jsx. `reference`
// here is only ever used as an opaque lookup key; the backend
// (owner-scoped — see get_resource_payment_or_404) decides everything
// else. `suppressAuthRedirect` (see api/client.js's handleUnauthorized)
// opts this one request out of the global hard-redirect-to-/login an
// unrecoverable 401 would otherwise trigger: the callback page already
// owns its own lost-auth UX and the callback URL (reference included)
// that must survive a sign-in round trip, so it — not the global
// interceptor — needs to be the one deciding where "sign in" sends her.
export async function getResourcePaymentStatus(reference) {
  const { data } = await apiClient.get(`/resources/payments/${encodeURIComponent(reference)}`, {
    suppressAuthRedirect: true,
  })
  return {
    reference: data?.reference,
    status: data?.status,
    purchaseActivated: !!data?.purchaseActivated,
    reconciliationRequired: !!data?.reconciliationRequired,
    reason: data?.reason || null,
    resourceSlug: data?.resourceSlug || null,
    courseSlug: data?.courseSlug || null,
    bundleSlug: data?.bundleSlug || null,
  }
}

// POST /api/v1/resources/uploads/protected — multipart. Axios sets the
// multipart boundary itself when given a FormData body; never set
// Content-Type manually here (mirrors uploadMedia() in api/media.js).
// Does not touch any Resource row — the caller attaches the returned
// protectedFilePath to a Resource via the ordinary create/update flow.
export async function uploadProtectedResourceFile(file) {
  if (!USE_MOCK) {
    const formData = new FormData()
    formData.append('file', file)
    const { data } = await apiClient.post('/resources/uploads/protected', formData)
    return {
      protectedFilePath: data.protectedFilePath,
      protectedOriginalFilename: data.protectedOriginalFilename,
      fileFormat: data.fileFormat,
      fileSize: data.fileSize,
    }
  }
  return delay(
    {
      protectedFilePath: `mock-protected-${Date.now()}-${file.name}`,
      protectedOriginalFilename: file.name,
      fileFormat: (file.name.split('.').pop() || '').toUpperCase(),
      fileSize: file.size,
    },
    600,
  )
}

function toApiPayload(form) {
  return {
    name: form.name,
    slug: form.slug || undefined,
    subtitle: form.subtitle || undefined,
    shortDescription: form.shortDescription || undefined,
    description: form.description || [],
    // Media contract: null clears the cover; leaving the key out keeps it.
    coverMediaId: form.coverMedia?.id ?? null,
    galleryMediaIds: (form.images || []).map((img) => img.media?.id || img.id).filter(Boolean),
    type: form.type || undefined,
    topicSlugs: form.topicSlugs || (form.topicSlug ? [form.topicSlug] : []),
    tagSlugs: form.tagSlugs || [],
    authorSlug: form.authorSlug || undefined,
    authorName: form.authorName || undefined,
    price: form.price === '' || form.price == null ? 0 : Number(form.price),
    currency: form.currency || undefined,
    // Only a premium Resource is sold; for any other access type `prices`
    // is omitted so stored rows survive a temporary access-type change.
    ...(form.accessType === 'premium' && form.prices ? { prices: form.prices } : {}),
    accessType: form.accessType || 'direct_download',
    checkoutMode: form.checkoutMode || undefined,
    // Meaningful only for circle_only — the backend's own _apply_fields
    // normalizes this to 'all_members' for every other accessType, so
    // sending the form's current value unconditionally is safe.
    circleAccessLevel: form.circleAccessLevel || 'all_members',
    fileUrl: form.fileUrl || undefined,
    externalUrl: form.externalUrl || undefined,
    protectedFilePath: form.protectedFilePath || undefined,
    protectedOriginalFilename: form.protectedOriginalFilename || undefined,
    fileFormat: form.fileFormat || undefined,
    fileSize: form.fileSize === '' || form.fileSize == null ? undefined : Number(form.fileSize),
    pageCount: form.pageCount === '' || form.pageCount == null ? undefined : Number(form.pageCount),
    ...estimatedTimePayload(form),
    sponsorSlug: form.sponsorSlug || undefined,
    sponsored: !!form.sponsored,
    featured: !!form.featured,
    status: form.status || 'draft',
    publishedDate: form.publishedDate || undefined,
    seo: form.seo || undefined,
  }
}

// Optional estimated time: nothing set -> all null (no estimate);
// "self_paced" never carries numbers; a range only when an upper bound is set.
export function estimatedTimePayload(form) {
  const unit = form.estimatedTimeUnit || null
  const number = (v) => (v === '' || v == null ? null : Number(v))
  if (!unit) return { estimatedTimeValue: null, estimatedTimeMaxValue: null, estimatedTimeUnit: null }
  if (unit === 'self_paced') return { estimatedTimeValue: null, estimatedTimeMaxValue: null, estimatedTimeUnit: unit }
  return { estimatedTimeValue: number(form.estimatedTimeValue), estimatedTimeMaxValue: number(form.estimatedTimeMaxValue), estimatedTimeUnit: unit }
}

export async function createResource(form) {
  const { data } = await apiClient.post('/resources', toApiPayload(form))
  return mapResource(data)
}

export async function updateResource(slug, form, expectedUpdatedAt) {
  const { data } = await apiClient.put(`/resources/${slug}`, withExpectedVersion(toApiPayload(form), expectedUpdatedAt), STUDIO_EDITOR_REQUEST)
  return mapResource(data)
}

export async function deleteResource(slug) {
  await apiClient.delete(`/resources/${slug}`)
}
