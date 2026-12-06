import { apiClient, USE_MOCK, STUDIO_EDITOR_REQUEST, withExpectedVersion } from './client'
import { delay, paginate } from './mockUtils'
import { regionFilterOptions, matchesRegion, matchesCountry } from '../mock/geography'
import { attachMockCountry, countryOptionsFromItems } from './geography'
import { mapMediaRef } from '../utils/media'
import { normalizeAchievements, normalizeAwards, normalizeTimeline } from '../utils/personEvidence'

// The mock people dataset is only needed when VITE_USE_MOCK=true —
// dynamic-imported so a real-mode production build never fetches it.
let _mockPeople
async function loadMockPeople() {
  if (!_mockPeople) _mockPeople = await import('../mock/people')
  return _mockPeople
}

// Exported so PersonProfilePage can map the server's Person bootstrap
// (the same PersonSchema shape the API returns) without a second mapper.
export function mapPerson(p) {
  if (!p) return null
  return {
    updatedAt: p.updated_at || null,
    id: p.id,
    slug: p.slug,
    name: p.name,
    pronouns: p.pronouns || '',
    photo: p.photo?.public_url || null,
    photoMedia: mapMediaRef(p.photo),
    photoMediaId: p.photo?.id || null,
    title: p.title,
    // `organization_id` is always present (even when the linked
    // Organization is still a draft, so the CMS editor can pre-select
    // it); the nested `organization` object is only ever populated when
    // that Organization is published — see PersonSchema.get_organization.
    organizationId: p.organization_id || p.organization?.id || null,
    organizationSlug: p.organization?.slug || null,
    organization: p.organization?.name || null,
    organizationLogo: mapMediaRef(p.organization?.logo),
    location: p.location,
    countryCode: p.country?.code || p.country_code || null,
    country: p.country ? { code: p.country.code, name: p.country.name, region: p.country.region } : null,
    industry: p.industry,
    profession: p.profession,
    expertise: p.expertise || [],
    featuredQuote: p.featured_quote,
    shortBio: p.short_bio,
    // Ordered content-block list — same shape as Article.content, rendered
    // with the shared ArticleContent component and edited with the shared
    // ArticleBlockEditor. Mock-mode demo data still carries a plain string,
    // wrapped into a single paragraph block so both modes share one shape.
    bio: Array.isArray(p.bio) ? p.bio : p.bio ? [{ type: 'paragraph', text: p.bio }] : [],
    // Claim evidence: legacy strings and new objects, one shape
    // (utils/personEvidence.js — mirrors backend person_evidence.py).
    achievements: normalizeAchievements(p.achievements),
    careerTimeline: normalizeTimeline(p.career_timeline),
    awards: normalizeAwards(p.awards),
    website: p.website,
    social: p.social || {},
    // GEO Phase 4A — editorial sources & references (PersonDetailSchema);
    // only the single-profile payload carries them, list items get [].
    sources: Array.isArray(p.sources) ? p.sources : [],
    // GEO Phase 4B — credentials & qualifications (PersonDetailSchema only).
    credentials: Array.isArray(p.credentials) ? p.credentials : [],
    // The nested Series objects PersonSchema already returns — kept as a
    // lightweight {slug, name} list so PersonProfilePage's "Featured in"
    // needs no per-series refetch. (Mock-mode data bypasses mapPerson and
    // carries only seriesSlugs.)
    series: (p.series || []).filter((s) => s?.slug).map((s) => ({ slug: s.slug, name: s.name })),
    seriesSlugs: (p.series || []).map((s) => s.slug),
    status: p.status || 'published',
    // seo.ogImage/ogImageAlt are resolved server-side from
    // seo.ogImageMediaId (PersonSchema.get_seo, same as Article's).
    seo: p.seo || null,
    seoOgMedia: p.seo?.ogImageMediaId
      ? mapMediaRef({ id: p.seo.ogImageMediaId, public_url: p.seo.ogImage || null, alt_text: p.seo.ogImageAlt })
      : null,
    featured: p.featured,
  }
}

export async function fetchPeople(params = {}) {
  if (!USE_MOCK) {
    const { data } = await apiClient.get('/people', { params })
    return { ...data, items: data.items.map(mapPerson) }
  }
  const { people } = await loadMockPeople()
  let results = [...people]
  if (params.country) results = results.filter((p) => matchesCountry(p.countryCode, params.country))
  if (params.region) results = results.filter((p) => matchesRegion(p.countryCode, params.region))
  if (params.industry) results = results.filter((p) => p.industry === params.industry)
  if (params.expertise) results = results.filter((p) => p.expertise.includes(params.expertise))
  if (params.series) results = results.filter((p) => p.seriesSlugs.includes(params.series))
  if (params.organization) results = results.filter((p) => p.organizationSlug === params.organization)
  if (params.query) {
    const q = params.query.toLowerCase()
    results = results.filter((p) => p.name.toLowerCase().includes(q) || p.organization?.toLowerCase().includes(q))
  }
  results.sort((a, b) => (b.featured ? 1 : 0) - (a.featured ? 1 : 0))
  const page = paginate(results, params)
  return delay({ ...page, items: page.items.map(attachMockCountry) })
}

// Studio pickers: every profile, page by page (the API caps a page at 100),
// so a profile beyond the first page can still be connected or removed.
export async function fetchAllPeople(params = {}) {
  if (USE_MOCK) return (await fetchPeople({ ...params, pageSize: 200 })).items
  const items = []
  for (let page = 1; page <= 50; page += 1) {
    const res = await fetchPeople({ ...params, page, pageSize: 100 })
    items.push(...res.items)
    const pages = res.pagination?.totalPages ?? 1
    if (page >= pages || res.items.length === 0) break
  }
  return items
}

export async function fetchPersonBySlug(slug) {
  if (!USE_MOCK) {
    try {
      const { data } = await apiClient.get(`/people/${slug}`)
      return mapPerson(data)
    } catch (err) {
      if (err.response?.status === 404) return null
      throw err
    }
  }
  const { getPersonBySlug } = await loadMockPeople()
  return delay(attachMockCountry(getPersonBySlug(slug)))
}

// Filter dropdown options are derived from whichever people actually
// exist — in mock mode from the static array, in real mode from a large
// unfiltered page of the real API — so a filter never offers a country or
// industry with zero results. Async either way so callers don't need two
// code paths.
export async function fetchPeopleFilterOptions() {
  if (!USE_MOCK) {
    const { data } = await apiClient.get('/people', { params: { pageSize: 200 } })
    const all = data.items.map(mapPerson)
    return {
      countries: countryOptionsFromItems(all),
      regions: regionFilterOptions(),
      industries: [...new Set(all.map((p) => p.industry))].filter(Boolean).sort(),
      expertise: [...new Set(all.flatMap((p) => p.expertise))].filter(Boolean).sort(),
    }
  }
  const { people } = await loadMockPeople()
  const enriched = people.map(attachMockCountry)
  return delay({
    countries: countryOptionsFromItems(enriched),
    regions: regionFilterOptions(),
    industries: [...new Set(people.map((p) => p.industry))].sort(),
    expertise: [...new Set(people.flatMap((p) => p.expertise))].sort(),
  })
}

// POST/PUT /api/v1/people — CMS create/update. Field names mirror
// PersonInputSchema's camelCase data_keys exactly, so AdminPersonEditor's
// form state can be sent straight through.
export async function createPerson(payload) {
  if (!USE_MOCK) {
    const { data } = await apiClient.post('/people', payload)
    return mapPerson(data)
  }
  return delay({ ...payload, id: `mock-${Date.now()}`, slug: payload.slug })
}

export async function updatePerson(slug, payload, expectedUpdatedAt) {
  if (!USE_MOCK) {
    const { data } = await apiClient.put(`/people/${slug}`, withExpectedVersion(payload, expectedUpdatedAt), STUDIO_EDITOR_REQUEST)
    return mapPerson(data)
  }
  return delay({ ...payload, slug: payload.slug || slug })
}

// Hard delete — the backend rejects this with a 409 if the person is
// referenced by any article, so the CMS should offer archiving (status:
// "archived", via updatePerson) as the safe alternative for established
// profiles rather than calling this blindly.
export async function deletePerson(slug) {
  if (!USE_MOCK) {
    await apiClient.delete(`/people/${slug}`)
    return
  }
  return delay(undefined)
}
