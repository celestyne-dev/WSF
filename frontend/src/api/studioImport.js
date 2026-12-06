import { apiClient } from './client'

// Hardening Batch C6: structured import / export. Conversion and validation
// only; nothing here saves. Applying a result changes the editor's unsaved
// draft, and the editor's own Save does the write.
const EDITOR_REQUEST = { suppressAuthRedirect: true, keepSessionOnAuthFailure: true }

export async function importMarkdown(markdown, target) {
  return (await apiClient.post('/studio/markdown/import', { markdown, target }, EDITOR_REQUEST)).data
}

export async function exportMarkdown(blocks, target, includeAnswers = false) {
  return (await apiClient.post('/studio/markdown/export', { blocks, target, includeAnswers }, EDITOR_REQUEST)).data
}

// `document` may be the parsed object or the pasted text (the server then
// reports JSON syntax errors with a line and column).
export async function validateCourseImport(document) {
  return (await apiClient.post('/learning/admin/programs/import/validate', { document }, EDITOR_REQUEST)).data
}

export async function createCourseFromImport(document) {
  return (await apiClient.post('/learning/admin/programs/import', { document }, EDITOR_REQUEST)).data
}

export async function validateCurriculumImport(programId, document) {
  return (await apiClient.post(`/learning/admin/programs/${programId}/import/validate`, { document }, EDITOR_REQUEST)).data
}

export async function exportCourse(programId, includeAnswers = false) {
  return (await apiClient.get(`/learning/admin/programs/${programId}/export`, { params: includeAnswers ? { answers: 1 } : {} })).data
}

// Hardening C7: a new draft copy of a course's content (server-side; no
// learners, purchases or commercial settings are copied).
export async function duplicateCourse(programId) {
  return (await apiClient.post(`/learning/admin/programs/${programId}/duplicate`, {}, EDITOR_REQUEST)).data
}
