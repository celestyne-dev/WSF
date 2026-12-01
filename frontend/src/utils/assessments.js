// Learning expansion Phase 6: shared assessment helpers (Studio and learner).

// The approved defaults: pass mark 70%, unlimited attempts, best score
// counts, no shuffling, no time limit, right/wrong feedback.
export const DEFAULT_ASSESSMENT_SETTINGS = {
  title: '', instructions: '', required: false, passingScore: 70, maxAttempts: null, scorePolicy: 'best',
  shuffleQuestions: false, shuffleOptions: false, timeLimitMinutes: null, feedback: 'correctness', allowRetakeAfterPass: true,
}

// One line of rules for a learner, e.g. "5 questions · pass mark 70% · ...".
export function describeRules(state) {
  if (!state) return []
  return [
    `${state.questionCount} question${state.questionCount === 1 ? '' : 's'}`,
    `pass mark ${state.passingScore}%`,
    state.maxAttempts == null ? 'unlimited attempts' : `${state.maxAttempts} attempt${state.maxAttempts === 1 ? '' : 's'}`,
    state.scorePolicy === 'latest' ? 'your latest attempt counts' : 'your best score counts',
    state.timeLimitMinutes ? `${state.timeLimitMinutes}-minute time limit` : null,
  ].filter(Boolean)
}
