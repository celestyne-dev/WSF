import { apiClient } from './client'
import { mapLearningProgram, mapModule } from './learning'
import { mapCertificate } from './certificates'

// First-party WSF Learning enrollment + lesson-progress tracking — free
// or circle_only published programs only (external/product programs are
// never internally enrollable; see backend
// app/services/learning_enrollments.py and api/v1/learning_enrollments.py).
// Real-backend only, same convention as api/eventRegistrations.js — no
// mock-mode branch.
function mapEnrollment(e) {
  if (!e) return null
  return {
    id: e.id,
    status: e.status,
    enrolledAt: e.enrolled_at,
    withdrawnAt: e.withdrawn_at,
    completedAt: e.completed_at,
    completedLessons: e.completed_lessons,
    totalLessons: e.total_lessons,
    progressPercent: e.progress_percent,
    completedLessonIds: Array.isArray(e.completed_lesson_ids) ? e.completed_lesson_ids : [],
    programAvailable: e.program_available !== false,
    // Owner-only safe access state (spec section J) — never a provider/
    // payment id, just whether THIS learner can currently see the
    // protected curriculum and, if not, a stable reason the UI can
    // render a clear message from (never overloaded onto
    // programAvailable, which stays purely about program status).
    canAccessCurriculum: e.can_access_curriculum ?? e.canAccessCurriculum ?? true,
    accessReason: e.access_reason ?? e.accessReason ?? null,
    // WSF Certificate of Completion (backend-issued only): whether this
    // program issues one, and the learner's active certificate if issued.
    certificateEnabled: !!(e.certificate_enabled ?? e.certificateEnabled),
    certificate: mapCertificate(e.certificate),
    // The first lesson (curriculum order) not yet completed; null when all are.
    nextLessonId: e.next_lesson_id ?? null,
    // Optional final assessment: public summary + the learner's own result.
    finalAssessment: e.final_assessment || null,
    finalAssessmentBestScore: e.final_assessment_best_score ?? null,
    finalAssessmentPassed: !!e.final_assessment_passed,
    finalAssessmentAttempts: e.final_assessment_attempts ?? 0,
    // Where the learner left off (opening a lesson records it; it never
    // marks the lesson complete).
    lastLessonId: e.last_lesson_id ?? null,
    lastLessonTitle: e.last_lesson_title ?? null,
    lastAccessedAt: e.last_accessed_at ?? null,
    // Completed, certificate earned, but the account's email isn't verified
    // yet: the certificate is issued as soon as it is.
    certificatePendingVerification: !!e.certificate_pending_verification,
    // Phase 7: what completion still needs, and lessons closed by
    // sequential unlocking (both decided by the server).
    completionRequirements: Array.isArray(e.completion_requirements) ? e.completion_requirements : [],
    sequentialUnlock: e.sequential_unlock || 'off',
    lockedLessonIds: Array.isArray(e.locked_lesson_ids) ? e.locked_lesson_ids : [],
    program: mapLearningProgram(e.program),
  }
}

function mapAdminEnrollment(e) {
  if (!e) return null
  return {
    id: e.id,
    status: e.status,
    enrolledAt: e.enrolled_at,
    withdrawnAt: e.withdrawn_at,
    completedAt: e.completed_at,
    completedLessons: e.completed_lessons,
    totalLessons: e.total_lessons,
    progressPercent: e.progress_percent,
    learnerName: e.learner_name,
    learnerEmail: e.learner_email,
    learnerCountry: e.learner_country,
    assessmentBestScore: e.final_assessment_best_score ?? null,
    assessmentPassed: !!e.final_assessment_passed,
    assessmentAttempts: e.final_assessment_attempts ?? 0,
    certificateNumber: e.certificate_number ?? null,
  }
}

export async function enrollInProgram(programId) {
  const { data } = await apiClient.post('/learning-enrollments', { program_id: programId })
  return { enrolled: !!data?.enrolled, enrollment: mapEnrollment(data?.enrollment) }
}

export async function checkLearningEnrollment(programId) {
  const { data } = await apiClient.get('/learning-enrollments/check', { params: { programId } })
  return { enrolled: !!data?.enrolled, enrollment: mapEnrollment(data?.enrollment) }
}

// params: { state, page, perPage } — state: current|completed|withdrawn
export async function fetchMyLearningEnrollments(params = {}) {
  const { data } = await apiClient.get('/learning-enrollments/me', {
    params: { state: params.state, page: params.page, perPage: params.perPage },
  })
  return {
    items: (data.items || []).map(mapEnrollment),
    pagination: data.pagination,
  }
}

// The protected curriculum (spec section H) — full lesson content,
// returned only once the backend confirms ownership + enrollment/
// program availability + program-content eligibility (free, or
// circle_only with current Circle access). Never fall back to the
// public outline on failure here — the caller must show a clear
// "access required" state instead of stale content.
export async function fetchProtectedCurriculum(enrollmentId) {
  const { data } = await apiClient.get(`/learning-enrollments/${enrollmentId}/curriculum`)
  return Array.isArray(data) ? data.map(mapModule) : []
}

export async function withdrawFromProgram(enrollmentId) {
  const { data } = await apiClient.post(`/learning-enrollments/${enrollmentId}/withdraw`)
  return mapEnrollment(data?.enrollment)
}

// Records "last opened lesson" for resume. Best effort: a failure never
// interrupts reading, and opening a lesson never completes it.
export async function recordLessonVisit(enrollmentId, lessonId) {
  try {
    await apiClient.post(`/learning-enrollments/${enrollmentId}/lessons/${lessonId}/visit`)
  } catch {
    // ignored on purpose
  }
}

export async function markLessonComplete(enrollmentId, lessonId) {
  const { data } = await apiClient.post(`/learning-enrollments/${enrollmentId}/lessons/${lessonId}/complete`)
  return mapEnrollment(data?.enrollment)
}

export async function markLessonIncomplete(enrollmentId, lessonId) {
  const { data } = await apiClient.delete(`/learning-enrollments/${enrollmentId}/lessons/${lessonId}/complete`)
  return mapEnrollment(data?.enrollment)
}

// --- Admin (learning.manage) --------------------------------------------

// params: { state, q, page, perPage }
// Pagination nested inside `data` (not the `meta=` kwarg) so the shared
// response interceptor's bare-array reshaping never fires and `counts`
// survives alongside `items` — same convention as
// fetchAdminEventRegistrations() in api/eventRegistrations.js. Because
// that bypasses the interceptor, `data.pagination` still carries the
// backend's raw snake_case keys and needs the same manual camelCase
// mapping fetchSavedItems() applies in api/saved.js.
export async function fetchAdminLearningEnrollments(programId, params = {}) {
  const { data } = await apiClient.get(`/learning/admin/programs/${programId}/enrollments`, {
    params: { state: params.state, q: params.q, page: params.page, perPage: params.perPage, enrolledFrom: params.enrolledFrom || undefined, enrolledTo: params.enrolledTo || undefined },
  })
  const pagination = data?.pagination || {}
  return {
    items: (data.items || []).map(mapAdminEnrollment),
    counts: data.counts || {},
    pagination: {
      page: pagination.page || 1,
      pageSize: pagination.per_page,
      totalItems: pagination.total || 0,
      totalPages: pagination.total_pages || 0,
    },
  }
}

// Optional final assessment of the learner's own enrollment.
export async function fetchFinalAssessment(enrollmentId) {
  const { data } = await apiClient.get(`/learning-enrollments/${enrollmentId}/assessment`)
  return data
}

export async function submitFinalAssessment(enrollmentId, answers) {
  const { data } = await apiClient.post(`/learning-enrollments/${enrollmentId}/assessment`, { answers })
  return { result: data.result, enrollment: mapEnrollment(data.enrollment) }
}

// Learning expansion Phase 5: listening positions for protected audio
// blocks only (external players are never tracked).
export async function fetchMediaPositions(enrollmentId, lessonId) {
  const { data } = await apiClient.get(`/learning-enrollments/${enrollmentId}/lessons/${lessonId}/media-positions`)
  return data && typeof data === 'object' ? data : {}
}

export async function saveMediaPosition(enrollmentId, lessonId, blockId, position, duration) {
  await apiClient.put(`/learning-enrollments/${enrollmentId}/lessons/${lessonId}/media-positions`, {
    blockId, position: Math.max(0, Math.floor(position)), duration: Number.isFinite(duration) ? Math.floor(duration) : undefined,
  })
}

// Learning expansion Phase 6: graded assessments (lesson quizzes, module
// assessments, the final assessment). The server picks the question order,
// keeps the deadline and the autosaved answers, and grades.
export async function fetchAssessments(enrollmentId) {
  const { data } = await apiClient.get(`/learning-enrollments/${enrollmentId}/assessments`)
  return Array.isArray(data) ? data : []
}

export async function startAssessment(enrollmentId, ident) {
  const { data } = await apiClient.post(`/learning-enrollments/${enrollmentId}/assessments/sessions`, ident)
  return data
}

export async function saveAssessmentAnswers(enrollmentId, sessionId, answers) {
  await apiClient.put(`/learning-enrollments/${enrollmentId}/assessments/sessions/${sessionId}`, { answers })
}

export async function submitAssessment(enrollmentId, sessionId, answers) {
  const { data } = await apiClient.post(`/learning-enrollments/${enrollmentId}/assessments/sessions/${sessionId}/submit`, { answers })
  return { result: data.result, enrollment: mapEnrollment(data.enrollment) }
}

export async function fetchAssessmentHistory(enrollmentId, ident) {
  const { data } = await apiClient.get(`/learning-enrollments/${enrollmentId}/assessments/history`, { params: ident })
  return Array.isArray(data) ? data : []
}

// Learning expansion Phase 7: the learner's own written assignments.
const assignmentUrl = (enrollmentId, lessonId, key) => `/learning-enrollments/${enrollmentId}/lessons/${lessonId}/assignments/${encodeURIComponent(key)}`

export async function fetchAssignments(enrollmentId) {
  const { data } = await apiClient.get(`/learning-enrollments/${enrollmentId}/assignments`)
  return Array.isArray(data) ? data : []
}

export async function fetchAssignment(enrollmentId, lessonId, key) {
  const { data } = await apiClient.get(assignmentUrl(enrollmentId, lessonId, key))
  return data
}

export async function saveAssignmentDraft(enrollmentId, lessonId, key, body) {
  const { data } = await apiClient.put(assignmentUrl(enrollmentId, lessonId, key), { body })
  return data
}

export async function submitAssignment(enrollmentId, lessonId, key, body) {
  const { data } = await apiClient.post(`${assignmentUrl(enrollmentId, lessonId, key)}/submit`, { body })
  return { assignment: data.assignment, enrollment: mapEnrollment(data.enrollment) }
}

// Learning expansion Phase 8: pending assessments and assignments, and
// reviewer feedback, for all of the learner's active courses at once.
export async function fetchLearningOverview() {
  const { data } = await apiClient.get('/learning-enrollments/me/overview')
  return data && typeof data === 'object' ? data : {}
}
