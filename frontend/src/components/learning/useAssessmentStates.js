import { useCallback, useEffect, useState } from 'react'
import { fetchAssessments } from '../../api/learningEnrollments'

// Learning expansion Phase 6: where the learner stands on every graded
// assessment of the course (one request for the whole course).
export default function useAssessmentStates(enrollmentId, enabled = true) {
  const [states, setStates] = useState({ key: null, items: [] })
  const key = enabled && enrollmentId ? String(enrollmentId) : null
  const reload = useCallback(() => {
    if (!key) return Promise.resolve()
    return fetchAssessments(enrollmentId).then((items) => setStates({ key, items })).catch(() => {})
  }, [key, enrollmentId])
  useEffect(() => {
    if (!key) return undefined
    let active = true
    fetchAssessments(enrollmentId).then((items) => active && setStates({ key, items })).catch(() => {})
    return () => {
      active = false
    }
  }, [key, enrollmentId])
  return { items: states.key === key ? states.items : [], reload }
}

export function findState(items, { scope, lessonId = null, moduleId = null }) {
  return (items || []).find((s) => s.scope === scope && (scope !== 'lesson' || s.lessonId === lessonId) && (scope !== 'module' || s.moduleId === moduleId)) || null
}
