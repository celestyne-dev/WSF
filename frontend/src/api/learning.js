import { apiClient, USE_MOCK } from './client'
import { delay, paginate } from './mockUtils'
import { mapMediaRef } from '../utils/media'
import { programFormToPayload } from '../utils/learningProgramPayload'

// Learning / Courses & Programs CMS — structured educational offerings
// (short courses, masterclasses, programs, learning series). Deliberately
// NOT a full LMS: no quizzes or grades (see backend app/models/learning.py).
// Enrollment, progress and Certificates of Completion live in their own
// API modules. Public read functions support VITE_USE_MOCK=true; the admin
// surface is real-backend only, same convention as Directory/Editorial-
// Workflow CMS.

let _mockLearning
async function loadMockLearning() {
  if (!_mockLearning) _mockLearning = await import('../mock/learning')
  return _mockLearning
}

function mapInstructor(a) {
  if (!a) return null
  return { id: a.id, slug: a.slug, name: a.name, role: a.role || null, photo: mapMediaRef(a.photo) }
}

function mapOrganizationRef(o) {
  if (!o) return null
  return { id: o.id, slug: o.slug, name: o.name, logo: mapMediaRef(o.logo) }
}

function mapProductRef(p) {
  if (!p) return null
  return {
    id: p.id,
    slug: p.slug,
    name: p.name,
    price: p.price,
    salePrice: p.sale_price ?? p.salePrice ?? null,
    currency: p.currency || 'USD',
    status: p.status,
    isAvailable: p.is_available ?? p.isAvailable ?? true,
  }
}

function mapEventRef(e) {
  if (!e) return null
  return {
    id: e.id,
    slug: e.slug,
    title: e.title,
    date: e.date,
    endDate: e.end_date ?? e.endDate ?? null,
    location: e.location || null,
    format: e.format || null,
    status: e.status,
    registrationUrl: e.registration_url ?? e.registrationUrl ?? null,
    ticketPrice: e.ticket_price ?? e.ticketPrice ?? null,
    currency: e.currency || null,
  }
}

function mapLesson(l) {
  if (!l) return null
  return {
    id: l.id,
    title: l.title,
    lessonType: l.lesson_type || l.lessonType || 'text',
    summary: l.summary || '',
    content: Array.isArray(l.content) ? l.content : [],
    article: l.article ? { id: l.article.id, slug: l.article.slug, title: l.article.title } : null,
    resource: l.resource ? { id: l.resource.id, slug: l.resource.slug, name: l.resource.name } : null,
    externalUrl: l.external_url || l.externalUrl || null,
    durationMinutes: l.duration_minutes ?? l.durationMinutes ?? null,
    sortOrder: l.sort_order ?? l.sortOrder ?? 0,
    // Video/recording metadata (no hosting; embedUrl is backend-derived
    // for allowlisted providers only). The outline shape carries only
    // videoProvider + hasTranscript, never the URL or transcript itself.
    videoProvider: l.video_provider ?? l.videoProvider ?? null,
    embedUrl: l.embed_url ?? l.embedUrl ?? null,
    transcript: l.transcript || '',
    hasTranscript: !!(l.transcript || l.hasTranscript),
    captionsUrl: l.captions_url ?? l.captionsUrl ?? null,
    thumbnail: mapMediaRef(l.thumbnail),
    // Free preview (Phase 2): readable without enrollment when the course
    // allows it. `contentAvailable` is false on outline lessons, whose body
    // the server withheld from this viewer.
    isPreview: !!(l.is_preview ?? l.isPreview),
    contentAvailable: l.contentAvailable ?? true,
    // Phase 7: closed by sequential unlocking for this learner (no body sent).
    locked: !!l.locked,
    lockedReason: l.locked_reason || null,
  }
}

export function mapModule(m) {
  if (!m) return null
  return {
    id: m.id,
    title: m.title,
    description: m.description || '',
    sortOrder: m.sort_order ?? m.sortOrder ?? 0,
    lessons: Array.isArray(m.lessons) ? m.lessons.map(mapLesson) : [],
    // Phase 6: Studio gets the full definition, learners a summary (no questions).
    assessment: m.assessment && typeof m.assessment === 'object' ? m.assessment : null,
  }
}

function mapStats(stats) {
  const s = stats || {}
  return {
    moduleCount: s.moduleCount || 0,
    lessonCount: s.lessonCount || 0,
    videoLessonCount: s.videoLessonCount || 0,
    totalMinutes: s.totalMinutes || null,
    format: s.format || null,
    formatLabel: s.formatLabel || null,
  }
}

// Shared mapper for public list cards, public detail, and admin rows — the
// backend excludes different subsets of fields per shape (see
// schemas/learning.py's summary/admin-summary/full variants), so every
// field here is read defensively and simply absent where the API omitted it.
export function mapLearningProgram(p) {
  if (!p) return null
  return {
    id: p.id,
    slug: p.slug,
    title: p.title,
    subtitle: p.subtitle || '',
    shortDescription: p.short_description ?? p.shortDescription ?? '',
    programType: p.program_type ?? p.programType ?? 'course',
    difficultyLevel: p.difficulty_level ?? p.difficultyLevel ?? null,
    audience: Array.isArray(p.audience) ? p.audience : [],
    topics: Array.isArray(p.topics) ? p.topics.map((t) => ({ slug: t.slug, name: t.name })) : [],
    overview: Array.isArray(p.overview) ? p.overview : [],
    learningOutcomes: Array.isArray(p.learning_outcomes ?? p.learningOutcomes) ? (p.learning_outcomes ?? p.learningOutcomes) : [],
    prerequisites: Array.isArray(p.prerequisites) ? p.prerequisites : [],
    durationValue: p.duration_value ?? p.durationValue ?? null,
    // WSF Career Hub display metadata (server-computed; display only).
    format: p.format || null,
    estimatedTime: p.estimatedTime || null,
    circleInclusion: p.circleInclusion || null,
    viewerMembershipLabel: p.viewerMembershipLabel || null,
    durationUnit: p.duration_unit ?? p.durationUnit ?? null,
    heroMedia: mapMediaRef(p.hero_media ?? p.heroMedia),
    primaryInstructor: mapInstructor(p.primary_instructor ?? p.primaryInstructor),
    coInstructors: Array.isArray(p.co_instructors ?? p.coInstructors) ? (p.co_instructors ?? p.coInstructors).map(mapInstructor) : [],
    providerOrganization: mapOrganizationRef(p.provider_organization ?? p.providerOrganization),
    deliveryMode: p.delivery_mode ?? p.deliveryMode ?? 'self_paced',
    primaryFormat: p.primary_format ?? p.primaryFormat ?? null,
    events: Array.isArray(p.events) ? p.events.map(mapEventRef) : [],
    accessType: p.access_type ?? p.accessType ?? 'free',
    // Free courses: true = sign in and enroll to read lessons; false = public.
    registrationRequired: !!(p.registration_required ?? p.registrationRequired),
    // Server's authoritative answer: is the whole curriculum readable by
    // anyone (public course)? Never derived from accessType alone.
    lessonsPublic: p.lessonsPublic ?? ((p.access_type ?? p.accessType) === 'free' && !(p.registration_required ?? p.registrationRequired)),
    // UI guidance only (spec section K) — never authoritative. The
    // backend's public detail payload sets these directly (not via the
    // marshmallow schema), already camelCase.
    requiresCircle: !!p.requiresCircle,
    viewerCanAccess: p.viewerCanAccess ?? (p.access_type ?? p.accessType) === 'free',
    // D3c: an unpublished partner course WSF reopened for revisions, shown
    // only to learners already enrolled in it.
    underRevision: !!p.underRevision,
    // Standalone purchase (eligible product courses): {formatted, currency,
    // checkoutAvailable, checkoutMode, viewerOwns} or null. Guidance only.
    purchase: p.purchase || null,
    checkoutMode: p.checkout_mode ?? p.checkoutMode ?? 'account',
    product: mapProductRef(p.product),
    externalUrl: p.external_url ?? p.externalUrl ?? null,
    modules: Array.isArray(p.modules) ? p.modules.map(mapModule) : [],
    relatedArticles: Array.isArray(p.related_articles ?? p.relatedArticles) ? (p.related_articles ?? p.relatedArticles) : [],
    relatedResources: Array.isArray(p.related_resources ?? p.relatedResources) ? (p.related_resources ?? p.relatedResources) : [],
    // WSF Certificate of Completion: public flag (WSF-owned, opted-in
    // programs only) plus the Studio settings on admin payloads.
    certificateAvailable: !!p.certificateAvailable,
    certificateEnabled: !!(p.certificate_enabled ?? p.certificateEnabled),
    certificateTitle: p.certificate_title ?? p.certificateTitle ?? '',
    certificateSignatoryName: p.certificate_signatory_name ?? p.certificateSignatoryName ?? '',
    certificateSignatoryTitle: p.certificate_signatory_title ?? p.certificateSignatoryTitle ?? '',
    // Text-first catalog facts (server-derived, display only): module/
    // lesson counts, total minutes and Text-based/Mixed/Video-led.
    skills: Array.isArray(p.skills) ? p.skills : [],
    stats: mapStats(p.stats),
    lifetimeIncluded: !!p.lifetimeIncluded,
    lifetimeAccess: p.lifetime_access ?? p.lifetimeAccess ?? 'default',
    // Public summary of the optional final assessment (no questions).
    assessment: p.finalAssessment && typeof p.finalAssessment === 'object' && !Array.isArray(p.finalAssessment) ? p.finalAssessment : null,
    // Studio only: the full question list (with answers).
    finalAssessmentQuestions: Array.isArray(p.final_assessment) ? p.final_assessment : [],
    finalAssessmentRequired: !!(p.final_assessment_required ?? p.finalAssessmentRequired),
    finalAssessmentPassingScore: p.final_assessment_passing_score ?? p.finalAssessmentPassingScore ?? 70,
    finalAssessmentSettings: p.final_assessment_settings && typeof p.final_assessment_settings === 'object' ? p.final_assessment_settings : null,
    completionRules: p.completion_rules && typeof p.completion_rules === 'object' ? p.completion_rules : null,
    sequentialUnlock: p.sequential_unlock || 'off',
    learningPaths: Array.isArray(p.learningPaths) ? p.learningPaths : [],
    // Batch D6b: live sponsorships (detail) and the card's one-line label.
    sponsorships: Array.isArray(p.sponsorships) ? p.sponsorships : [],
    sponsorship: p.sponsorship && typeof p.sponsorship === 'object' ? p.sponsorship : null,
    // Phase 8: what the course contains and what completion asks for (public facts).
    learningComponents: p.learningComponents && typeof p.learningComponents === 'object' ? p.learningComponents : null,
    completionSummary: p.completionSummary && typeof p.completionSummary === 'object' ? p.completionSummary : null,
    featured: !!p.featured,
    status: p.status || 'published',
    publishedAt: p.published_at ?? p.publishedAt ?? null,
    archivedAt: p.archived_at ?? p.archivedAt ?? null,
    seo: p.seo || null,
    createdAt: p.created_at ?? p.createdAt ?? null,
    updatedAt: p.updated_at ?? p.updatedAt ?? null,
    // Studio only (admin payload): version token for the whole curriculum.
    curriculumVersion: p.curriculumVersion ?? null,
  }
}

// ---------------------------------------------------------------------------
// Public
// ---------------------------------------------------------------------------

// Which optional filters have real published content behind them (e.g.
// "Video lessons"), so the page never offers a filter that returns nothing.
export async function fetchLearningFacets() {
  if (USE_MOCK) return { lessonFormats: [], careerGoals: [], formats: [] }
  const { data } = await apiClient.get('/learning/meta/facets')
  return {
    lessonFormats: Array.isArray(data?.lessonFormats) ? data.lessonFormats : [],
    careerGoals: Array.isArray(data?.careerGoals) ? data.careerGoals : [],
    formats: Array.isArray(data?.formats) ? data.formats : [],
  }
}

export async function fetchLearningPrograms(params = {}) {
  if (!USE_MOCK) {
    const { data } = await apiClient.get('/learning', {
      params: {
        programType: params.programType || undefined,
        difficultyLevel: params.difficultyLevel || undefined,
        deliveryMode: params.deliveryMode || undefined,
        accessType: params.accessType || undefined,
        topic: params.topic || undefined,
        audience: params.audience || undefined,
        featured: params.featured || undefined,
        lessonFormat: params.lessonFormat || undefined,
        format: params.format || undefined,
        goal: params.goal || undefined,
        q: params.q || undefined,
        page: params.page,
        pageSize: params.pageSize,
      },
    })
    return { ...data, items: data.items.map(mapLearningProgram) }
  }
  const { learningPrograms } = await loadMockLearning()
  let results = learningPrograms.filter((p) => p.status === 'published')
  if (params.programType) results = results.filter((p) => p.programType === params.programType)
  if (params.difficultyLevel) results = results.filter((p) => p.difficultyLevel === params.difficultyLevel)
  if (params.deliveryMode) results = results.filter((p) => p.deliveryMode === params.deliveryMode)
  if (params.accessType) results = results.filter((p) => p.accessType === params.accessType)
  if (params.topic) results = results.filter((p) => p.topics.some((t) => t.slug === params.topic))
  if (params.audience) results = results.filter((p) => p.audience.includes(params.audience))
  if (params.featured) results = results.filter((p) => p.featured)
  if (params.q) {
    const q = params.q.toLowerCase()
    results = results.filter((p) => p.title.toLowerCase().includes(q))
  }
  results = [...results].sort((a, b) => Number(b.featured) - Number(a.featured))
  return delay(paginate(results, params))
}

export async function fetchLearningProgramBySlug(slug) {
  if (!USE_MOCK) {
    try {
      const { data } = await apiClient.get(`/learning/${slug}`)
      return mapLearningProgram(data)
    } catch (err) {
      if (err.response?.status === 404) return null
      throw err
    }
  }
  const { learningPrograms } = await loadMockLearning()
  const program = learningPrograms.find((p) => p.slug === slug && p.status === 'published')
  return delay(program || null)
}

// ---------------------------------------------------------------------------
// Admin — learning.manage. No mock-mode fallback, same convention as
// Directory/Taxonomy/Contact admin surfaces.
// ---------------------------------------------------------------------------

export async function fetchAdminLearningPrograms(params = {}) {
  const { data } = await apiClient.get('/learning/admin/programs', {
    params: {
      status: params.status || undefined,
      programType: params.programType || undefined,
      deliveryMode: params.deliveryMode || undefined,
      accessType: params.accessType || undefined,
      instructor: params.instructor || undefined,
      featured: params.featured || undefined,
      q: params.query || undefined,
      page: params.page,
      pageSize: params.pageSize || 20,
    },
  })
  return { items: data.items.map(mapLearningProgram), pagination: data.pagination }
}

export async function fetchAdminLearningProgram(id) {
  const { data } = await apiClient.get(`/learning/admin/programs/${id}`)
  return mapLearningProgram(data)
}

// The course editor's form -> API payload mapping lives in
// utils/learningProgramPayload.js (a pure module, so it is unit-tested).

// Studio writes keep the editor (and its unsaved work) on screen when the
// sign-in has expired, instead of redirecting to /login (platform hardening).
const EDITOR_REQUEST = { suppressAuthRedirect: true, keepSessionOnAuthFailure: true }

export async function createAdminLearningProgram(form) {
  const { data } = await apiClient.post('/learning/admin/programs', programFormToPayload(form), EDITOR_REQUEST)
  return mapLearningProgram(data)
}

// expectedUpdatedAt: the version the editor loaded; a newer save elsewhere
// gives 409 edit_conflict instead of being overwritten (Batch B4).
export async function updateAdminLearningProgram(id, form, expectedUpdatedAt) {
  const payload = programFormToPayload(form)
  if (expectedUpdatedAt) payload.expectedUpdatedAt = expectedUpdatedAt
  const { data } = await apiClient.patch(`/learning/admin/programs/${id}`, payload, EDITOR_REQUEST)
  return mapLearningProgram(data)
}

export function toCurriculumPayload(modules, { confirmRemoval = false, expectedVersion = null } = {}) {
  return {
    ...(expectedVersion ? { expectedCurriculumVersion: expectedVersion } : {}),
    // Removing lessons with learner progress needs an explicit confirmation
    // (the server answers 409 curriculum_removal_confirmation_required).
    confirmRemoval,
    modules: (modules || []).map((m) => ({
      id: m.id || undefined,
      title: m.title,
      description: m.description || undefined,
      // Phase 6: always sent as loaded/edited (null removes it), so saving
      // the curriculum never drops a module assessment.
      ...('assessment' in m ? { assessment: m.assessment || null } : {}),
      lessons: (m.lessons || []).map((l) => ({
        id: l.id || undefined,
        title: l.title,
        lessonType: l.lessonType || 'text',
        summary: l.summary || undefined,
        content: l.content || [],
        articleSlug: l.articleSlug || undefined,
        resourceSlug: l.resourceSlug || undefined,
        externalUrl: l.externalUrl || undefined,
        durationMinutes: l.durationMinutes === '' || l.durationMinutes == null ? undefined : Number(l.durationMinutes),
        isPreview: !!l.isPreview,
        // No videoProvider: the server detects it from the link, so a
        // changed link can never be saved with a stale provider.
        ...(l.lessonType === 'video' || l.lessonType === 'recording'
          ? {
              transcript: l.transcript || null,
              captionsUrl: l.captionsUrl || null,
              thumbnailMediaId: l.thumbnail?.id || null,
            }
          : {}),
      })),
    })),
  }
}

export async function updateAdminLearningCurriculum(id, modules, options = {}) {
  const { data } = await apiClient.put(`/learning/admin/programs/${id}/curriculum`, toCurriculumPayload(modules, options), EDITOR_REQUEST)
  return mapLearningProgram(data)
}

// ---------------------------------------------------------------------------
// Knowledge checks (immediate feedback; never blocks progress)
// ---------------------------------------------------------------------------

export async function checkKnowledgeAnswers(lessonId, answers) {
  const { data } = await apiClient.post(`/learning/lessons/${lessonId}/knowledge-check`, { answers })
  return Array.isArray(data?.results) ? data.results : []
}

// Studio: first-party learning statistics (backend services/learning_reports.py).
export async function fetchLearningReport(days = 30) {
  const { data } = await apiClient.get('/learning/admin/reports', { params: { days } })
  return data
}

// Learning expansion Phase 4: protected learning materials (PDF, DOCX,
// XLSX, PPTX) stored like premium Resource files. Studio manages them per
// course; learners only ever get a short-lived, access-checked link.
export async function fetchLearningMaterials(programId) {
  const { data } = await apiClient.get(`/learning/admin/programs/${programId}/materials`)
  return Array.isArray(data) ? data : []
}

export async function uploadLearningMaterial(programId, file, title) {
  const formData = new FormData()
  formData.append('programId', String(programId))
  formData.append('title', title || '')
  formData.append('file', file)
  const { data } = await apiClient.post('/learning/admin/materials/upload', formData)
  return data
}

export async function renameLearningMaterial(programId, materialId, title) {
  const { data } = await apiClient.patch(`/learning/admin/programs/${programId}/materials/${materialId}`, { title })
  return data
}

export async function deleteLearningMaterial(programId, materialId) {
  await apiClient.delete(`/learning/admin/programs/${programId}/materials/${materialId}`)
}

export async function requestLearningMaterialDownload(lessonId, materialId) {
  const { data } = await apiClient.post(`/learning/lessons/${lessonId}/materials/${materialId}/access`, null, { suppressAuthRedirect: true })
  return data.downloadUrl
}

// Learning expansion Phase 5: a 30-minute, access-checked playback link for
// a protected audio block (every request, each seek included, is checked
// again by the server).
export async function requestLearningAudioStream(lessonId, materialId) {
  const { data } = await apiClient.post(`/learning/lessons/${lessonId}/materials/${materialId}/access`, { purpose: 'stream' }, { suppressAuthRedirect: true })
  return data.streamUrl
}

// Studio (Phase 6): graded attempts for a course (scores only; answers are never stored).
export async function fetchAssessmentAttempts(programId) {
  const { data } = await apiClient.get(`/learning/admin/programs/${programId}/assessment-attempts`)
  return Array.isArray(data) ? data : []
}

// Studio (Phase 7): written assignment submissions and manual review.
export async function fetchSubmissions(programId, status) {
  const { data } = await apiClient.get(`/learning/admin/programs/${programId}/submissions`, { params: status ? { status } : {} })
  return Array.isArray(data) ? data : []
}

export async function fetchSubmission(submissionId) {
  const { data } = await apiClient.get(`/learning/admin/submissions/${submissionId}`)
  return data
}

export async function reviewSubmission(submissionId, decision, feedback) {
  const { data } = await apiClient.post(`/learning/admin/submissions/${submissionId}/review`, { decision, feedback })
  return data
}
