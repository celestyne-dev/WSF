import { useEffect, useId, useRef, useState } from 'react'
import { toast } from 'react-toastify'
import { ClipboardCheck, Clock } from 'lucide-react'
import { describeRules } from '../../utils/assessments'
import { fetchAssessmentHistory, saveAssessmentAnswers, startAssessment, submitAssessment } from '../../api/learningEnrollments'

// Learning expansion Phase 6: one graded assessment (lesson quiz, module
// assessment or final assessment) for the learner's own enrollment.
// The server chooses the question order, keeps the deadline and the
// autosaved answers, and does all the scoring: this component only shows
// questions, saves answers as they are chosen and reports the result in the
// detail the course allows.

function useCountdown(expiresAt) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    if (!expiresAt) return undefined
    const t = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(t)
  }, [expiresAt])
  if (!expiresAt) return null
  return Math.max(0, Math.floor((new Date(expiresAt).getTime() - now) / 1000))
}

export default function AssessmentRunner({ enrollmentId, ident, state, heading = 'Assessment', onFinished }) {
  const [session, setSession] = useState(null)
  const [answers, setAnswers] = useState({})
  const [index, setIndex] = useState(0)
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [history, setHistory] = useState(null)
  const saveTimer = useRef(null)
  const baseId = useId()
  const remaining = useCountdown(session?.expiresAt)

  useEffect(() => () => clearTimeout(saveTimer.current), [])

  async function begin() {
    setBusy(true)
    try {
      const data = await startAssessment(enrollmentId, ident)
      setSession(data)
      setAnswers(data.answers || {})
      setIndex(0)
      setResult(null)
      setConfirming(false)
    } catch (err) {
      toast.error(err?.response?.data?.error?.message || 'We couldn’t start this assessment. Please try again.')
    } finally {
      setBusy(false)
    }
  }

  function choose(question, optionId, checked) {
    const multiple = question.kind === 'multiple'
    const current = answers[question.id] || []
    const nextValue = multiple ? (checked ? [...current, optionId] : current.filter((v) => v !== optionId)) : [optionId]
    const next = { ...answers, [question.id]: nextValue }
    setAnswers(next)
    clearTimeout(saveTimer.current)
    saveTimer.current = setTimeout(() => {
      saveAssessmentAnswers(enrollmentId, session.sessionId, next).catch((err) => {
        if (err?.response?.data?.error?.code === 'time_expired') toast.info('Time is up: the answers saved before the deadline will be graded.')
      })
    }, 800)
  }

  async function submit() {
    clearTimeout(saveTimer.current)
    setBusy(true)
    try {
      const { result: graded, enrollment } = await submitAssessment(enrollmentId, session.sessionId, answers)
      setResult(graded)
      setConfirming(false)
      onFinished?.(enrollment, graded)
    } catch (err) {
      const code = err?.response?.data?.error?.code
      toast.error(err?.response?.data?.error?.message || 'We couldn’t submit your answers. Please try again.')
      if (code === 'assessment_changed' || code === 'already_submitted') setSession(null)
    } finally {
      setBusy(false)
    }
  }

  async function showHistory() {
    try {
      setHistory(await fetchAssessmentHistory(enrollmentId, ident))
    } catch {
      setHistory([])
    }
  }

  const rules = describeRules(result?.state || state)
  const live = result?.state || state
  const questions = session?.questions || []
  const question = questions[index]
  const unanswered = questions.filter((q) => !(answers[q.id] || []).length).length
  const byId = Object.fromEntries((result?.results || []).map((r) => [r.questionId, r]))

  return (
    <section aria-labelledby={`${baseId}-title`} className="my-8 rounded-card border border-taupe-200 bg-white p-6 sm:p-7">
      <p className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.14em] text-burgundy-600">
        <ClipboardCheck size={16} aria-hidden="true" /> {heading}
      </p>
      <h2 id={`${baseId}-title`} className="mt-2 font-serif text-2xl font-semibold text-charcoal">{live?.title || heading}</h2>
      <p className="mt-1 text-sm text-charcoal-600">{rules.join(' · ')}</p>
      {live?.required && <p className="mt-1 text-sm text-charcoal-600">Passing it is part of completing this course.</p>}
      {live?.recordedScore != null && (
        <p className="mt-1 text-sm font-semibold text-charcoal">
          {live.scorePolicy === 'latest' ? 'Latest' : 'Best'} score: {live.recordedScore}% · {live.passed ? 'Passed' : 'Not passed yet'}
        </p>
      )}
      {live?.attemptsUsed > 0 && (
        <p className="mt-1 text-xs text-charcoal-600">
          Attempts so far: {live.attemptsUsed}{live.attemptsRemaining != null ? ` · ${live.attemptsRemaining} left` : ''}{' '}
          <button type="button" onClick={showHistory} className="font-semibold text-burgundy-600 hover:underline">Previous attempts</button>
        </p>
      )}
      {history && (
        <ul className="mt-2 space-y-1 text-xs text-charcoal-600" aria-label="Previous attempts">
          {history.length === 0 && <li>No attempts yet.</li>}
          {history.map((a, i) => (
            <li key={i}>
              {new Date(a.submittedAt).toLocaleString()} · {a.score}% · {a.passed ? 'passed' : 'not passed'}
              {a.earlierVersion ? ' · taken on an earlier version of the questions' : ''}
            </li>
          ))}
        </ul>
      )}

      {!session && !result && (
        <div className="mt-5">
          {live?.instructions && <div className="mb-4 text-sm text-charcoal" dangerouslySetInnerHTML={{ __html: live.instructions }} />}
          {live?.canStart === false ? (
            <p className="text-sm text-charcoal-600" role="status">
              {live.attemptsRemaining === 0 ? 'You have used every attempt for this assessment.' : 'You have passed this assessment.'}
            </p>
          ) : (
            <button type="button" onClick={begin} disabled={busy} className="btn-primary !py-2.5 disabled:opacity-60">
              {busy ? 'Loading…' : live?.openSessionId ? 'Resume where you left off' : live?.attemptsUsed ? 'Retake the assessment' : 'Start the assessment'}
            </button>
          )}
        </div>
      )}

      {session && !result && question && (
        <div className="mt-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <nav aria-label="Questions" className="flex flex-wrap gap-1.5">
              {questions.map((q, i) => (
                <button key={q.id} type="button" onClick={() => setIndex(i)} aria-current={i === index ? 'step' : undefined}
                  aria-label={`Question ${i + 1}${(answers[q.id] || []).length ? ', answered' : ', not answered'}`}
                  className={`h-8 w-8 border text-sm font-semibold ${i === index ? 'border-plum-600 bg-plum-600 text-ivory' : (answers[q.id] || []).length ? 'border-plum-600 text-plum-600' : 'border-taupe-300 text-charcoal-600'}`}>
                  {i + 1}
                </button>
              ))}
            </nav>
            {remaining != null && (
              <p className={`inline-flex items-center gap-1.5 text-sm font-semibold ${remaining < 60 ? 'text-burgundy-600' : 'text-charcoal'}`} role="timer" aria-live={remaining < 60 ? 'assertive' : 'off'}>
                <Clock size={15} aria-hidden="true" /> {Math.floor(remaining / 60)}:{String(remaining % 60).padStart(2, '0')} left
              </p>
            )}
          </div>
          <fieldset className="mt-5">
            <legend className="text-[1.0625rem] font-medium text-charcoal">
              <span className="mr-1 text-charcoal-600">{index + 1}.</span> {question.prompt}
              {question.kind === 'multiple' && <span className="ml-1 text-sm font-normal text-charcoal-600">(choose all that apply)</span>}
              {question.points > 1 && <span className="ml-1 text-sm font-normal text-charcoal-600">({question.points} points)</span>}
            </legend>
            {question.scenario && <p className="mt-2 border-l-4 border-taupe-300 bg-cream px-3 py-2 text-sm text-charcoal">{question.scenario}</p>}
            <div className="mt-3 space-y-1.5">
              {question.options.map((o) => {
                const value = answers[question.id] || []
                const multiple = question.kind === 'multiple'
                return (
                  <label key={o.id} className="flex cursor-pointer items-start gap-3 rounded-control border border-taupe-200 px-3 py-2 text-base hover:border-taupe-400">
                    <input type={multiple ? 'checkbox' : 'radio'} name={`${baseId}-${question.id}`} checked={multiple ? value.includes(o.id) : value[0] === o.id}
                      onChange={(e) => choose(question, o.id, e.target.checked)} className="mt-1 h-4 w-4 shrink-0 accent-plum-600" />
                    <span className="text-charcoal">{o.text}</span>
                  </label>
                )
              })}
            </div>
          </fieldset>
          <div className="mt-5 flex flex-wrap items-center gap-2">
            <button type="button" onClick={() => setIndex(index - 1)} disabled={index === 0} className="btn-secondary !py-2 disabled:opacity-40">Previous question</button>
            {index < questions.length - 1 ? (
              <button type="button" onClick={() => setIndex(index + 1)} className="btn-secondary !py-2">Next question</button>
            ) : null}
            <button type="button" onClick={() => setConfirming(true)} disabled={busy} className="btn-primary !py-2 disabled:opacity-50">Submit answers</button>
          </div>
          <p className="mt-2 text-xs text-charcoal-600">Your answers are saved as you go; you can leave and resume this attempt.</p>
          {confirming && (
            <div className="mt-4 rounded-control border border-taupe-300 bg-cream p-4" role="alertdialog" aria-labelledby={`${baseId}-confirm`}>
              <p id={`${baseId}-confirm`} className="text-sm font-semibold text-charcoal">
                Submit now?{unanswered ? ` ${unanswered} question${unanswered === 1 ? ' is' : 's are'} not answered and will count as wrong.` : ''} You can’t change answers after submitting.
              </p>
              <div className="mt-3 flex gap-2">
                <button type="button" onClick={submit} disabled={busy} className="btn-primary !py-2">{busy ? 'Submitting…' : 'Yes, submit'}</button>
                <button type="button" onClick={() => setConfirming(false)} className="btn-secondary !py-2">Keep working</button>
              </div>
            </div>
          )}
        </div>
      )}

      {result && (
        <div className="mt-6" role="status">
          <div className="rounded-control bg-cream p-4">
            <p className="font-serif text-xl font-semibold text-charcoal">
              {result.score}% — {result.passed ? 'Passed' : `Not passed (pass mark ${result.passingScore}%)`}
            </p>
            {result.late && <p className="mt-1 text-sm text-charcoal-600">Time ran out: the answers saved before the deadline were graded.</p>}
            {result.completed && <p className="mt-1 text-sm text-charcoal-600">Course complete.</p>}
          </div>
          {result.results?.length > 0 && (
            <ol className="mt-4 space-y-2 text-sm">
              {questions.map((q, i) => {
                const r = byId[q.id]
                if (!r) return null
                return (
                  <li key={q.id} className="border border-taupe-200 p-3">
                    <p className="font-medium text-charcoal">{i + 1}. {q.prompt}</p>
                    <p className={`mt-1 font-semibold ${r.correct ? 'text-emerald-700' : 'text-burgundy-600'}`}>{r.correct ? '✓ Correct' : '✗ Incorrect'}</p>
                    {r.correctOptionIds && !r.correct && (
                      <p className="mt-1 text-charcoal-600">Correct answer: {q.options.filter((o) => r.correctOptionIds.includes(o.id)).map((o) => o.text).join(', ')}</p>
                    )}
                    {r.explanation && <p className="mt-1 text-charcoal-600">{r.explanation}</p>}
                  </li>
                )
              })}
            </ol>
          )}
          {result.state?.canStart && (
            <button type="button" onClick={begin} className="btn-secondary mt-4 !py-2">Try again</button>
          )}
        </div>
      )}
    </section>
  )
}
