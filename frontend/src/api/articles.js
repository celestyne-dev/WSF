import { apiClient, USE_MOCK } from './client'
import { delay, paginate } from './mockUtils'
import { RESERVED_SLUGS } from '../constants/routes'
import { mapMediaRef } from '../utils/media'
import { mapLearningProgram } from './learning'
import { mapResource } from './resources'

// Mock article/author/topic datasets are only ever needed when
// VITE_USE_MOCK=true — dynamic-importing them here (instead of a static
// top-of-file import) keeps them out of the real-mode production bundle
// entirely; a real-mode build never executes this function, so the
// mock/* chunks it would pull in are never requested by the browser.
let _mockDeps
async function loadMockDeps() {
  if (!_mockDeps) {
    const [articlesMod, authorsMod, topicsMod] = await Promise.all([
      import('../mock/articles'),
      import('../mock/authors'),
      import('../mock/topics'),
    ])
    _mockDeps = {
      articles: articlesMod.articles,
      findBySlug: articlesMod.getArticleBySlug,
      getAuthorBySlug: authorsMod.getAuthorBySlug,
      getTopicBySlug: topicsMod.getTopicBySlug,
    }
  }
  return _mockDeps
}

// Mock articles only carry flat slug strings; attach the same nested
// author/topic shape the real API returns (see mapArticle) so shared
// components never need to know which mode is active.
async function enrichMockArticle(a) {
  if (!a) return null
  const { getAuthorBySlug, getTopicBySlug } = await loadMockDeps()
  return {
    ...a,
    author: getAuthorBySlug(a.authorSlug) || null,
    coAuthors: (a.coAuthorSlugs || []).map((s) => getAuthorBySlug(s)).filter(Boolean),
    topic: getTopicBySlug(a.topicSlugs?.[0]) || null,
  }
}

// The backend nests full objects (author, topics, hero_media, ...) instead
// of the mock's flat slug strings / bare path strings — this maps a
// backend Article into the exact shape components already expect, so
// nothing downstream needs to change.
export function mapArticle(a) {
  if (!a) return null
  return {
    id: a.id,
    slug: a.slug,
    title: a.title,
    subtitle: a.subtitle,
    excerpt: a.excerpt,
    heroImage: a.hero_media?.public_url || null,
    heroMedia: mapMediaRef(a.hero_media),
    heroMediaId: a.hero_media?.id || null,
    heroImageAlt: a.hero_media?.alt_text || '',
    heroImageCaption: a.hero_image_caption,
    // The Article's own credit, else the hero image's stored credit; never invented.
    heroImageCredit: a.hero_image_credit || a.hero_media?.credit || null,
    // Editor-recorded "Updated" date (never derived from any save).
    editorialUpdatedAt: a.editorial_updated_at || null,
    // Structured provenance: public profiles only (backend article_experts.py).
    experts: Array.isArray(a.experts) ? a.experts.filter((e) => e && e.name && e.href) : [],
    // Studio's stored references (the editor dump: role + authorSlug/personSlug).
    expertRefs: Array.isArray(a.experts) ? a.experts.filter((e) => e && (e.authorSlug || e.personSlug)) : [],
    authorSlug: a.author?.slug,
    // Nested, already-resolved objects — cards prefer these over looking an
    // author/topic up by slug themselves (only the mock branch needs the
    // slug-lookup fallback, since raw mock articles don't carry them).
    author: a.author
      ? {
          slug: a.author.slug,
          name: a.author.name,
          role: a.author.role,
          headline: a.author.headline || null,
          expertise: Array.isArray(a.author.expertise) ? a.author.expertise.filter((x) => typeof x === 'string' && x.trim()) : [],
          shortBio: a.author.short_bio || null,
          photo: a.author.photo?.public_url || null,
          photoMedia: mapMediaRef(a.author.photo),
        }
      : null,
    coAuthors: (a.co_authors || []).map((x) => ({ slug: x.slug, name: x.name, role: x.role, photo: x.photo?.public_url || null, photoMedia: mapMediaRef(x.photo) })),
    coAuthorSlugs: (a.co_authors || []).map((x) => x.slug),
    publishDate: a.publish_date,
    updatedDate: a.updated_at,
    readingTime: a.reading_time,
    categorySlug: a.category?.slug || null,
    topic: a.topics?.[0] ? { slug: a.topics[0].slug, name: a.topics[0].name } : null,
    topicSlugs: (a.topics || []).map((t) => t.slug),
    tagSlugs: (a.tags || []).map((t) => t.slug),
    seriesSlug: a.series?.slug || null,
    relatedPersonSlugs: (a.related_people || []).map((p) => p.slug),
    // Women Who Shaped History (backend app/services/women_history.py).
    historySection: Boolean(a.history_section),
    historyPeriodSlugs: a.history_period_slugs || [],
    historyCollectionSlugs: a.history_collection_slugs || [],
    impactAreaSlugs: a.impact_area_slugs || [],
    relatedOrganizationSlugs: (a.related_organizations || []).map((o) => o.slug),
    relatedArticleSlugs: (a.related_articles || []).map((x) => x.slug),
    // AI Search / GEO Phase 3A — the minimal public facts the Article
    // JSON-LD builder needs (status included so it can drop anything not
    // published, exactly like the server's _article_entity_fields()).
    category: a.category ? { slug: a.category.slug, name: a.category.name, status: a.category.status } : null,
    topics: (a.topics || []).map((t) => ({ slug: t.slug, name: t.name, status: t.status })),
    topicDisclaimers: (a.topics || []).filter((t) => t.disclaimer && t.status === 'published').map((t) => ({ slug: t.slug, name: t.name, text: t.disclaimer })),
    tags: (a.tags || []).map((t) => ({ slug: t.slug, name: t.name, status: t.status })),
    relatedPeople: (a.related_people || []).map((p) => ({ slug: p.slug, name: p.name, status: p.status })),
    relatedOrganizations: (a.related_organizations || []).map((o) => ({ slug: o.slug, name: o.name, status: o.status })),
    // Editor-entered sources/references, already validated server-side
    // (camelCase keys exactly as the API returns them).
    sources: Array.isArray(a.sources) ? a.sources : [],
    featured: a.featured,
    promoted: a.promoted,
    isSponsored: a.is_sponsored,
    // AdSense Phase 3: Studio-only (absent from public payloads).
    adsExcluded: a.ads_excluded === true,
    sponsor: a.sponsor,
    sponsorId: a.sponsor_id || null,
    // Present only when an admin explicitly linked a real Sponsor record —
    // prefer this over the freeform `sponsor` dict above when rendering
    // disclosure (see ArticlePage.jsx).
    sponsorRecord: a.sponsorRecord
      ? {
          id: a.sponsorRecord.id,
          campaignName: a.sponsorRecord.campaign_name,
          publicName: a.sponsorRecord.publicName,
          disclosureLabel: a.sponsorRecord.disclosure_label,
          logo: mapMediaRef(a.sponsorRecord.logo),
          organization: a.sponsorRecord.organization
            ? { slug: a.sponsorRecord.organization.slug, name: a.sponsorRecord.organization.name }
            : null,
        }
      : null,
    status: a.status,
    // Editorial workflow metadata — only ever present on an authenticated
    // admin/editor read (see admin_article_summary_schema/ArticleSchema's
    // own docstring in the backend: never part of a public payload), so
    // these are simply undefined on a public article/list read.
    scheduledAt: a.scheduled_at || null,
    approvedAt: a.approved_at || null,
    approvedBy: a.approved_by ? { id: a.approved_by.id, fullName: a.approved_by.full_name, email: a.approved_by.email } : null,
    seo: a.seo,
    content: a.content,
    // Generative-AI editorial transparency (see backend Article model's
    // AI_INVOLVEMENT_VALUES). aiEditorialNotes is internal-only — the
    // backend already omits it from the public schema for anyone who isn't
    // an editor with permission to edit this article, so it's simply
    // undefined here on a public read; the CMS editor (which loads through
    // the same authenticated GET) receives it normally.
    // Per-article comments (backend app/services/comments.py comment_state).
    commentsMode: a.comments_mode || 'on',
    commentsCloseAfterDays: a.comments_close_after_days ?? null,
    aiInvolvement: a.ai_involvement || 'none',
    humanReviewed: !!a.human_reviewed,
    aiDisclosureRequired: !!a.ai_disclosure_required,
    aiDisclosureText: a.ai_disclosure_text || '',
    aiEditorialNotes: a.ai_editorial_notes || '',
  }
}

// GET /api/v1/articles?topic=&series=&author=&page=
export async function fetchArticles(params = {}) {
  if (!USE_MOCK) {
    const { data } = await apiClient.get('/articles', { params })
    return { ...data, items: data.items.map(mapArticle) }
  }
  const { articles } = await loadMockDeps()
  let results = articles.filter((a) => a.status === 'published')
  if (params.topic) results = results.filter((a) => a.topicSlugs.includes(params.topic))
  if (params.series) results = results.filter((a) => a.seriesSlug === params.series)
  if (params.author) results = results.filter((a) => a.authorSlug === params.author)
  if (params.category) results = results.filter((a) => a.categorySlug === params.category)
  if (params.person) results = results.filter((a) => a.relatedPersonSlugs.includes(params.person))
  if (params.organization) results = results.filter((a) => a.relatedOrganizationSlugs.includes(params.organization))
  if (params.query) {
    const q = params.query.toLowerCase()
    results = results.filter(
      (a) => a.title.toLowerCase().includes(q) || a.excerpt.toLowerCase().includes(q),
    )
  }
  results = [...results].sort((a, b) => new Date(b.publishDate) - new Date(a.publishDate))
  const page = paginate(results, params)
  const items = await Promise.all(page.items.map(enrichMockArticle))
  return delay({ ...page, items })
}

// GET /api/v1/articles/{slug} — flat public URL is /{slug}; reserved-slug
// protection lives here so the CMS and the SPA share one source of truth.
export async function fetchArticleBySlug(slug) {
  if (RESERVED_SLUGS.includes(slug)) return delay(null)
  if (!USE_MOCK) {
    try {
      const { data } = await apiClient.get(`/articles/${slug}`)
      return mapArticle(data)
    } catch (err) {
      if (err.response?.status === 404) return null
      throw err
    }
  }
  const { findBySlug } = await loadMockDeps()
  return delay(await enrichMockArticle(findBySlug(slug)))
}

// GET /articles/{slug}/recommendations — the page's de-duplicated blocks
// (backend services/article_recommendations.py).
export function mapArticleRecommendations(r) {
  return {
    bodyArticles: (r?.bodyArticles || []).map(mapArticle),
    upNext: r?.upNext ? mapArticle(r.upNext) : null,
    related: (r?.related || []).map(mapArticle),
    moreFromAuthor: (r?.moreFromAuthor || []).map(mapArticle),
    sidebar: (r?.sidebar || []).map(mapArticle),
    learning: (r?.learning || []).map(mapLearningProgram),
    resources: (r?.resources || []).map(mapResource),
  }
}

export async function fetchArticleRecommendations(slug) {
  if (USE_MOCK) return mapArticleRecommendations({})
  return mapArticleRecommendations((await apiClient.get(`/articles/${slug}/recommendations`)).data)
}

export async function fetchRelatedArticles(slugs = []) {
  if (!USE_MOCK) {
    const { data } = await apiClient.post('/articles/related', { slugs })
    return data.map(mapArticle)
  }
  const { findBySlug } = await loadMockDeps()
  const found = slugs.map((s) => findBySlug(s)).filter(Boolean)
  return delay(await Promise.all(found.map(enrichMockArticle)))
}

export function isReservedSlug(slug) {
  return RESERVED_SLUGS.includes(slug)
}

// POST/PUT /api/v1/articles — admin create/update. Field names mirror
// ArticleInputSchema's camelCase data_keys exactly, so the editor form can
// send its state straight through.
// Studio writes keep the editor (and its unsaved draft) on screen when the
// sign-in has expired, instead of redirecting to /login (platform hardening).
const EDITOR_REQUEST = { suppressAuthRedirect: true, keepSessionOnAuthFailure: true }

export async function createArticle(payload) {
  if (!USE_MOCK) {
    const { data } = await apiClient.post('/articles', payload, EDITOR_REQUEST)
    return mapArticle(data)
  }
  return delay({ ...payload, id: `mock-${Date.now()}`, slug: payload.slug })
}

// expectedUpdatedAt: the version the editor loaded; a newer save elsewhere
// gives 409 edit_conflict instead of being overwritten.
export async function updateArticle(slug, payload, expectedUpdatedAt) {
  if (!USE_MOCK) {
    const body = expectedUpdatedAt ? { ...payload, expectedUpdatedAt } : payload
    const { data } = await apiClient.put(`/articles/${slug}`, body, EDITOR_REQUEST)
    return mapArticle(data)
  }
  return delay({ ...payload, slug: payload.slug || slug })
}

// ---------------------------------------------------------------------------
// Editorial workflow actions (Draft -> Review -> Approve -> Schedule ->
// Publish -> Archive) and the Editorial Calendar feed — admin-only, and
// deliberately real-backend-only with no mock branch (same convention as
// the Directory CMS admin actions in api/directory.js): production must
// never depend on mock scheduling, and there's nothing meaningful for a
// static mock dataset to simulate for a scheduler-driven transition.
// ---------------------------------------------------------------------------

export async function submitArticleForReview(slug) {
  const { data } = await apiClient.post(`/articles/${slug}/submit-review`)
  return mapArticle(data)
}

export async function requestArticleChanges(slug, note) {
  const { data } = await apiClient.post(`/articles/${slug}/request-changes`, note ? { note } : {})
  return mapArticle(data)
}

export async function moveArticleToDraft(slug) {
  const { data } = await apiClient.post(`/articles/${slug}/move-to-draft`)
  return mapArticle(data)
}

export async function approveArticle(slug) {
  const { data } = await apiClient.post(`/articles/${slug}/approve`)
  return mapArticle(data)
}

export async function scheduleArticle(slug, scheduledAtIso) {
  const { data } = await apiClient.post(`/articles/${slug}/schedule`, { scheduledAt: scheduledAtIso })
  return mapArticle(data)
}

export async function rescheduleArticle(slug, scheduledAtIso) {
  const { data } = await apiClient.post(`/articles/${slug}/reschedule`, { scheduledAt: scheduledAtIso })
  return mapArticle(data)
}

export async function unscheduleArticle(slug) {
  const { data } = await apiClient.post(`/articles/${slug}/unschedule`)
  return mapArticle(data)
}

export async function publishArticleNow(slug) {
  const { data } = await apiClient.post(`/articles/${slug}/publish`)
  return mapArticle(data)
}

export async function archiveArticle(slug) {
  const { data } = await apiClient.post(`/articles/${slug}/archive`)
  return mapArticle(data)
}

// GET /api/v1/articles/calendar?start=&end=&status=&author=&topic=&series=
// Always date-range-bounded — never fetches every article. `start`/`end`
// are ISO datetime strings (UTC).
export async function fetchEditorialCalendar({ start, end, status, author, topic, series } = {}) {
  const { data } = await apiClient.get('/articles/calendar', {
    params: { start, end, status, author, topic, series },
  })
  return data.map(mapArticle)
}

// Platform hardening Batch B4: article revision history (editors of this
// article only). A revision's `data` is the article as it was saved, in the
// same shape the editor loads, so it is mapped the same way.
export async function fetchArticleRevisions(slug) {
  const { data } = await apiClient.get(`/articles/${slug}/revisions`)
  return data
}

export async function fetchArticleRevision(slug, revisionId) {
  const { data } = await apiClient.get(`/articles/${slug}/revisions/${revisionId}`)
  return {
    ...data,
    article: mapArticle(data.data || {}),
    missingMedia: data.missingMedia || { hero: false, ogImage: false, blocks: [] },
  }
}
