import { useEffect, useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { toast } from 'react-toastify'
import { fetchAdminLearningProgram, fetchAssessmentAttempts, fetchSubmission, fetchSubmissions, reviewSubmission } from '../../api/learning'
import AdminPageHeader from '../../components/cms/AdminPageHeader'
import PageLoader from '../../components/ui/PageLoader'
import EmptyState from '../../components/ui/EmptyState'
import { formatDate } from '../../utils/format'

// Learning expansion Phases 6-7: review written assignment submissions
// (manual grading with feedback) and see graded assessment attempts for one
// course. Staff with Learning permissions only (the server checks). Drafts
// are never shown; learners' quiz answers are never stored.
const FILTERS = [
  { value: 'submitted', label: 'Awaiting review' },
  { value: '', label: 'All' },
  { value: 'needs_revision', label: 'Revision requested' },
  { value: 'passed', label: 'Passed' },
  { value: 'not_passed', label: 'Not passed' },
]
const DECISIONS = [
  { value: 'passed', label: 'Pass' },
  { value: 'needs_revision', label: 'Ask for a revision' },
  { value: 'not_passed', label: 'Not passed' },
]

function Review({ submissionId, onDone }) {
  const [item, setItem] = useState(null)
  const [decision, setDecision] = useState('passed')
  const [feedback, setFeedback] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    let active = true
    fetchSubmission(submissionId).then((data) => {
      if (!active) return
      setItem(data)
      setFeedback(data.feedback || '')
      if (data.status !== 'submitted') setDecision(data.status)
    }).catch(() => toast.error('Couldn’t load this submission.'))
    return () => {
      active = false
    }
  }, [submissionId])
  if (!item) return <PageLoader />
  async function save() {
    setBusy(true)
    try {
      await reviewSubmission(item.id, decision, feedback)
      toast.success('Review saved. The learner can see it now.')
      onDone()
    } catch (err) {
      toast.error(err?.response?.data?.error?.message || 'Couldn’t save the review.')
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="border border-taupe-200 bg-white p-5">
      <p className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">{item.lessonTitle} · revision {item.revision}</p>
      <h2 className="mt-1 font-serif text-xl font-semibold text-charcoal">{item.assignmentTitle}</h2>
      <p className="mt-1 text-sm text-charcoal-600">{item.learner} ({item.learnerEmail}) · submitted {item.submittedAt ? formatDate(item.submittedAt) : '—'} · {item.wordCount} words</p>
      {item.assignment?.instructions && <div className="mt-3 text-sm text-charcoal-600" dangerouslySetInnerHTML={{ __html: item.assignment.instructions }} />}
      <div className="mt-4 whitespace-pre-line border border-taupe-200 bg-cream p-4 text-base text-charcoal">{item.body}</div>
      {item.history?.length > 0 && (
        <details className="mt-3 text-sm">
          <summary className="cursor-pointer font-semibold text-charcoal">Earlier revisions ({item.history.length})</summary>
          {item.history.map((h) => (
            <div key={h.id} className="mt-2 border border-taupe-200 p-3">
              <p className="text-xs text-charcoal-600">Revision {h.revision} · {h.statusLabel}{h.reviewer ? ` · reviewed by ${h.reviewer}` : ''}</p>
              <p className="mt-1 whitespace-pre-line text-charcoal">{h.body}</p>
              {h.feedback && <p className="mt-1 text-charcoal-600">Feedback: {h.feedback}</p>}
            </div>
          ))}
        </details>
      )}
      <fieldset className="mt-4">
        <legend className="text-sm font-semibold text-charcoal">Decision</legend>
        <div className="mt-2 flex flex-wrap gap-4 text-sm">
          {DECISIONS.map((d) => (
            <label key={d.value} className="inline-flex items-center gap-1.5"><input type="radio" name="decision" checked={decision === d.value} onChange={() => setDecision(d.value)} /> {d.label}</label>
          ))}
        </div>
      </fieldset>
      <label htmlFor="review-feedback" className="mt-3 block text-sm font-semibold text-charcoal">Feedback for the learner (optional)</label>
      <textarea id="review-feedback" rows={5} value={feedback} onChange={(e) => setFeedback(e.target.value)} className="mt-1 w-full border border-taupe-300 px-3 py-2 text-sm" />
      <div className="mt-3 flex gap-2">
        <button type="button" onClick={save} disabled={busy} className="btn-primary !px-4 !py-2 text-sm">{busy ? 'Saving…' : 'Save review'}</button>
        <button type="button" onClick={onDone} className="btn-secondary !px-4 !py-2 text-sm">Back to the list</button>
      </div>
      <p className="mt-2 text-xs text-charcoal-600">Graded by people only: WSF uses no automated or AI grading.</p>
    </div>
  )
}

export default function AdminLearningSubmissions() {
  const { id: programId } = useParams()
  const [program, setProgram] = useState(undefined)
  const [status, setStatus] = useState('submitted')
  const [items, setItems] = useState(null)
  const [attempts, setAttempts] = useState(null)
  const [open, setOpen] = useState(null)
  const [reload, setReload] = useState(0)

  useEffect(() => {
    let active = true
    fetchAdminLearningProgram(programId).then((p) => active && setProgram(p || null)).catch(() => active && setProgram(null))
    return () => {
      active = false
    }
  }, [programId])
  useEffect(() => {
    let active = true
    fetchSubmissions(programId, status).then((rows) => active && setItems(rows)).catch(() => active && setItems([]))
    fetchAssessmentAttempts(programId).then((rows) => active && setAttempts(rows)).catch(() => active && setAttempts([]))
    return () => {
      active = false
    }
  }, [programId, status, reload])

  if (program === undefined) return <PageLoader />
  if (program === null) return <EmptyState title="Course not found" description="It may have been removed." />
  return (
    <div className="space-y-6">
      <AdminPageHeader title={`Submissions: ${program.title}`} description="Review written assignments and see graded attempts." actions={<Link to={`/admin/learning/${programId}`} className="btn-secondary !px-4 !py-2 text-xs">Back to the course</Link>} />
      {open ? (
        <Review submissionId={open} onDone={() => { setOpen(null); setReload((n) => n + 1) }} />
      ) : (
        <section className="border border-taupe-200 bg-white p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="font-serif text-lg font-semibold text-charcoal">Assignments</h2>
            <label className="text-sm text-charcoal-600">Show{' '}
              <select value={status} onChange={(e) => setStatus(e.target.value)} className="border border-taupe-300 px-2 py-1 text-sm">
                {FILTERS.map((f) => <option key={f.value} value={f.value}>{f.label}</option>)}
              </select>
            </label>
          </div>
          {items === null ? <PageLoader /> : items.length === 0 ? (
            <p className="mt-3 text-sm text-charcoal-600">Nothing here.</p>
          ) : (
            <table className="mt-3 w-full text-left text-sm">
              <thead><tr className="text-xs uppercase text-charcoal-600"><th className="py-2">Learner</th><th>Assignment</th><th>Status</th><th>Submitted</th><th><span className="sr-only">Action</span></th></tr></thead>
              <tbody>
                {items.map((row) => (
                  <tr key={row.id} className="border-t border-taupe-100">
                    <td className="py-2">{row.learner}<br /><span className="text-xs text-charcoal-600">{row.learnerEmail}</span></td>
                    <td>{row.assignmentTitle}<br /><span className="text-xs text-charcoal-600">{row.lessonTitle} · revision {row.revision}</span></td>
                    <td>{row.statusLabel}</td>
                    <td>{row.submittedAt ? formatDate(row.submittedAt) : '—'}</td>
                    <td><button type="button" onClick={() => setOpen(row.id)} className="font-semibold text-burgundy-600 hover:underline">{row.status === 'submitted' ? 'Review' : 'Open'}</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      )}
      <section className="border border-taupe-200 bg-white p-5">
        <h2 className="font-serif text-lg font-semibold text-charcoal">Graded assessment attempts</h2>
        <p className="text-xs text-charcoal-600">Scores and outcomes only; answers are never stored.</p>
        {attempts === null ? <PageLoader /> : attempts.length === 0 ? <p className="mt-3 text-sm text-charcoal-600">No attempts yet.</p> : (
          <table className="mt-3 w-full text-left text-sm">
            <thead><tr className="text-xs uppercase text-charcoal-600"><th className="py-2">Learner</th><th>Assessment</th><th>Score</th><th>Submitted</th></tr></thead>
            <tbody>
              {attempts.map((a) => (
                <tr key={a.id} className="border-t border-taupe-100">
                  <td className="py-2">{a.learner}</td>
                  <td>{a.title}{a.earlierVersion ? <span className="ml-1 text-xs text-burgundy-600">(earlier version of the questions)</span> : null}</td>
                  <td>{a.score}% · {a.passed ? 'passed' : 'not passed'}</td>
                  <td>{a.submittedAt ? formatDate(a.submittedAt) : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  )
}
