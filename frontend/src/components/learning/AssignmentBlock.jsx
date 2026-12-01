import { useEffect, useId, useState } from 'react'
import { toast } from 'react-toastify'
import { PenLine } from 'lucide-react'
import { fetchAssignment, saveAssignmentDraft, submitAssignment } from '../../api/learningEnrollments'

// Learning expansion Phase 7: a written assignment. The learner writes, saves
// a draft, and explicitly submits; staff review it and may ask for a
// revision. Only she and authorised staff ever see her answer and feedback.
const KIND_LABELS = { short: 'Short answer', long: 'Written response', scenario: 'Scenario', project: 'Practical project' }

const words = (text) => (text.trim() ? text.trim().split(/\s+/).length : 0)

export default function AssignmentBlock({ block, lessonId, enrollmentId, onAssignmentChange, Html, linkClass }) {
  const [view, setView] = useState(null)
  const [body, setBody] = useState('')
  const [busy, setBusy] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const baseId = useId()
  useEffect(() => {
    if (!enrollmentId || !lessonId || !block.id) return undefined
    let active = true
    fetchAssignment(enrollmentId, lessonId, block.id).then((data) => {
      if (!active) return
      setView(data)
      setBody(data.body || '')
    }).catch(() => {})
    return () => {
      active = false
    }
  }, [enrollmentId, lessonId, block.id])

  const title = block.title || KIND_LABELS[block.kind] || 'Assignment'
  const count = words(body)
  const tooShort = block.minWords && count < block.minWords
  const tooLong = block.maxWords && count > block.maxWords

  async function save() {
    setBusy(true)
    try {
      setView(await saveAssignmentDraft(enrollmentId, lessonId, block.id, body))
      toast.success('Draft saved. Only you can see it until you submit.')
    } catch (err) {
      toast.error(err?.response?.data?.error?.message || 'We couldn’t save your draft.')
    } finally {
      setBusy(false)
    }
  }

  async function send() {
    setBusy(true)
    try {
      const { assignment, enrollment } = await submitAssignment(enrollmentId, lessonId, block.id, body)
      setView(assignment)
      setConfirming(false)
      toast.success('Submitted for review.')
      onAssignmentChange?.(enrollment)
    } catch (err) {
      toast.error(err?.response?.data?.error?.message || 'We couldn’t submit your answer.')
    } finally {
      setBusy(false)
    }
  }

  const editable = view ? view.canEdit : true
  return (
    <section className="my-8 rounded-card border border-taupe-200 bg-white p-6" aria-labelledby={`${baseId}-t`}>
      <p className="inline-flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.14em] text-burgundy-600"><PenLine size={15} aria-hidden="true" /> {KIND_LABELS[block.kind] || 'Assignment'}{block.required ? ' · required' : ''}</p>
      <h3 id={`${baseId}-t`} className="mt-2 font-serif text-xl font-semibold text-charcoal">{title}</h3>
      {block.instructions && Html && <Html as="div" html={block.instructions} className={`mt-2 text-[1.0625rem] leading-relaxed text-charcoal ${linkClass || ''}`} />}
      {block.scenario && <p className="mt-3 whitespace-pre-line border-l-4 border-taupe-300 bg-cream px-3 py-2 text-sm text-charcoal">{block.scenario}</p>}
      {!enrollmentId ? (
        <p className="mt-4 text-sm text-charcoal-600">Enroll in the course to write and submit this assignment.</p>
      ) : (
        <>
          {view && (
            <p className="mt-4 text-sm font-semibold text-charcoal" role="status">
              Status: {view.statusLabel}{view.revision > 1 ? ` (revision ${view.revision})` : ''}
            </p>
          )}
          {view?.feedback && (
            <div className="mt-3 border border-taupe-200 bg-cream p-3 text-sm text-charcoal">
              <p className="font-semibold">Feedback{view.feedbackStatus === 'passed' ? ' · passed' : view.feedbackStatus === 'needs_revision' ? ' · revision requested' : view.feedbackStatus === 'not_passed' ? ' · not passed' : ''}</p>
              <p className="mt-1 whitespace-pre-line">{view.feedback}</p>
            </div>
          )}
          <label htmlFor={`${baseId}-body`} className="mt-4 block text-sm font-semibold text-charcoal">Your answer</label>
          <textarea id={`${baseId}-body`} value={body} onChange={(e) => setBody(e.target.value)} readOnly={!editable}
            rows={block.kind === 'short' ? 4 : 10} aria-describedby={`${baseId}-count`}
            className="mt-1 w-full rounded-control border border-taupe-300 px-3 py-2 text-base text-charcoal read-only:bg-cream focus:border-burgundy-500 focus:outline-none" />
          <p id={`${baseId}-count`} className={`mt-1 text-xs ${tooShort || tooLong ? 'text-burgundy-600' : 'text-charcoal-600'}`}>
            {count} word{count === 1 ? '' : 's'}{block.minWords ? ` · at least ${block.minWords}` : ''}{block.maxWords ? ` · at most ${block.maxWords}` : ''}
          </p>
          {editable && (
            <div className="mt-3 flex flex-wrap gap-2">
              <button type="button" onClick={save} disabled={busy} className="btn-secondary !py-2">Save draft</button>
              <button type="button" onClick={() => setConfirming(true)} disabled={busy || !body.trim() || tooShort || tooLong} className="btn-primary !py-2 disabled:opacity-50">Submit for review</button>
            </div>
          )}
          {confirming && (
            <div className="mt-3 rounded-control border border-taupe-300 bg-cream p-4" role="alertdialog" aria-labelledby={`${baseId}-c`}>
              <p id={`${baseId}-c`} className="text-sm font-semibold text-charcoal">Submit this answer for review? You can’t edit it while it is being reviewed.</p>
              <div className="mt-3 flex gap-2">
                <button type="button" onClick={send} disabled={busy} className="btn-primary !py-2">{busy ? 'Submitting…' : 'Yes, submit'}</button>
                <button type="button" onClick={() => setConfirming(false)} className="btn-secondary !py-2">Keep editing</button>
              </div>
            </div>
          )}
          {view?.history?.length > 1 && (
            <details className="mt-4 text-sm text-charcoal-600">
              <summary className="cursor-pointer font-semibold text-charcoal">Earlier submissions</summary>
              <ol className="mt-2 space-y-2">
                {view.history.slice(0, -1).map((h) => (
                  <li key={h.revision} className="border border-taupe-200 p-2">
                    Revision {h.revision} · {h.statusLabel}
                    {h.feedback && <p className="mt-1 whitespace-pre-line">Feedback: {h.feedback}</p>}
                  </li>
                ))}
              </ol>
            </details>
          )}
          <p className="mt-3 text-xs text-charcoal-600">Only you and the course team can see your answer. Private reflections elsewhere in the course stay on your device unless you paste them here.</p>
        </>
      )}
    </section>
  )
}
