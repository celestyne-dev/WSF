import AssessmentRunner from './AssessmentRunner'
import useAssessmentStates, { findState } from './useAssessmentStates'

// The optional end-of-course assessment, on the shared Phase 6 engine:
// questions arrive without answers in the order the server chose, answers
// are autosaved, and the server grades under the course's rules (attempts,
// best or latest score, time limit, feedback). By default retakes are
// unlimited, the best score counts and feedback is right/wrong only.
export default function FinalAssessment({ enrollment, onEnrollmentChange }) {
  const active = enrollment?.status === 'active' && !!enrollment?.finalAssessment
  const { items, reload } = useAssessmentStates(enrollment?.id, active)
  if (!active) return null
  const state = findState(items, { scope: 'final' })
  return (
    <AssessmentRunner
      enrollmentId={enrollment.id}
      ident={{ scope: 'final' }}
      state={state || { ...enrollment.finalAssessment, attemptsUsed: enrollment.finalAssessmentAttempts, recordedScore: enrollment.finalAssessmentBestScore, passed: enrollment.finalAssessmentPassed, canStart: true }}
      heading="Final assessment"
      onFinished={(updated) => {
        if (updated) onEnrollmentChange?.(updated)
        reload()
      }}
    />
  )
}
