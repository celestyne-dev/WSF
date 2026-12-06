// Batch D3b: Studio quality review of partner-authored courses (D3.5).
// Approval is always an explicit decision by a person with learning.manage,
// and it applies to the exact content version under review. Publishing then
// happens in the normal Studio course editor, which refuses any partner
// course whose content differs from the approved version.
import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { toast } from 'react-toastify'
import { CheckCircle2, MessageSquareWarning } from 'lucide-react'
import AdminPageHeader from '../../components/cms/AdminPageHeader'
import EmptyState from '../../components/ui/EmptyState'
import PageLoader from '../../components/ui/PageLoader'
import { approvePartnerReview, errorMessage, fetchPartnerReview, fetchPartnerReviews, requestPartnerChanges } from '../../api/adminPartners'
import { REVIEW_ACTION_LABELS, REVIEW_LABELS } from '../../utils/partnerCourseForm'
import { formatDate } from '../../utils/format'

const FILTERS = [
  { value: 'submitted', label: 'Waiting for review' },
  { value: 'approved', label: 'Approved, not published' },
  { value: 'changes_requested', label: 'Changes requested' },
  { value: 'draft', label: 'Partner drafts' },
  { value: 'published', label: 'Published' },
  { value: '', label: 'All' },
]

export default function AdminPartnerReviews() {
  const [filter, setFilter] = useState('submitted')
  const [loaded, setLoaded] = useState({ filter: null, rows: [] })
  useEffect(() => {
    let active = true
    fetchPartnerReviews(filter).then((r) => active && setLoaded({ filter, rows: r }))
      .catch(() => active && setLoaded({ filter, rows: [] }))
    return () => { active = false }
  }, [filter])
  const rows = loaded.filter === filter ? loaded.rows : undefined
  return (
    <div data-partner-reviews>
      <AdminPageHeader title="Partner course reviews" description="Courses written by learning partners. Nothing a partner writes is published until WSF approves that exact version." />
      <div className="mb-4 flex flex-wrap gap-2" role="group" aria-label="Filter by review status">
        {FILTERS.map((f) => (
          <button key={f.value || 'all'} type="button" onClick={() => setFilter(f.value)} aria-pressed={filter === f.value}
            className={`border px-3 py-1 text-xs font-semibold ${filter === f.value ? 'border-burgundy-600 bg-blush-50 text-burgundy-600' : 'border-taupe-300 text-charcoal-600'}`}>
            {f.label}
          </button>
        ))}
      </div>
      {rows === undefined ? <PageLoader /> : rows.length ? (
        <table className="w-full border border-taupe-200 bg-white text-sm">
          <thead className="bg-cream text-left text-xs uppercase tracking-wide text-charcoal-600">
            <tr><th className="p-2">Course</th><th className="p-2">Partner</th><th className="p-2">Status</th><th className="p-2">Submitted</th><th className="p-2">Lessons</th></tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id} className="border-t border-taupe-200">
                <td className="p-2"><Link to={`/admin/partner-reviews/${r.id}`} className="font-semibold text-burgundy-600 hover:underline">{r.title}</Link></td>
                <td className="p-2">{r.organization || '—'}</td>
                <td className="p-2">{REVIEW_LABELS[r.reviewStatus] || r.reviewStatus}</td>
                <td className="p-2">{r.submittedAt ? `${formatDate(r.submittedAt)}${r.submittedBy ? ` · ${r.submittedBy}` : ''}` : '—'}</td>
                <td className="p-2">{r.lessonCount}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : <EmptyState title="Nothing here" description="No partner courses with this status." />}
    </div>
  )
}

export function AdminPartnerReviewDetail() {
  const { id } = useParams()
  const [data, setData] = useState(undefined)
  const [notes, setNotes] = useState('')
  const [busy, setBusy] = useState(false)

  async function load() {
    try {
      setData(await fetchPartnerReview(id))
    } catch (err) {
      setData(null)
      toast.error(errorMessage(err, "Couldn't load this review."))
    }
  }
  useEffect(() => {
    load()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id])

  async function act(kind) {
    if (kind === 'changes' && !notes.trim()) {
      toast.error('Say what needs to change.')
      return
    }
    if (kind === 'approve' && !window.confirm('Approve this exact version? You confirm you reviewed the content, media rights, accessibility and learning claims.')) return
    setBusy(true)
    try {
      if (kind === 'approve') await approvePartnerReview(id, notes)
      else await requestPartnerChanges(id, notes)
      setNotes('')
      await load()
      toast.success(kind === 'approve' ? 'Approved. Set up access and price in the course editor, then publish.' : 'Sent back to the partner.')
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  if (data === undefined) return <PageLoader />
  if (data === null) return <EmptyState title="Not found" description="This partner course could not be loaded." />
  const canApprove = data.reviewStatus === 'submitted'
  const canSendBack = ['submitted', 'approved'].includes(data.reviewStatus) || (data.reviewStatus === 'published' && data.status !== 'published')
  return (
    <div className="space-y-5" data-partner-review-detail>
      <AdminPageHeader title={data.title} description={`${data.organization || 'Partner'} · ${REVIEW_LABELS[data.reviewStatus] || data.reviewStatus}`}
        actions={<Link to={`/admin/learning/${data.id}`} className="btn-secondary !px-4 !py-2 text-xs">Open in course editor</Link>} />
      {data.reviewStatus === 'approved' && (
        <p className={`border p-3 text-sm ${data.approvedVersionIsCurrent ? 'border-emerald-300 bg-emerald-50 text-emerald-900' : 'border-rose-300 bg-rose-50 text-rose-900'}`} role="status">
          {data.approvedVersionIsCurrent
            ? 'The current content is the approved version. Link a product and price in the course editor, then publish.'
            : 'The content changed after approval, so it can\'t be published. Send it back or review it again.'}
        </p>
      )}
      <section className="border border-taupe-200 bg-white p-5">
        <h3 className="mb-3 font-serif text-lg font-semibold">Review checklist</h3>
        <ul className="space-y-1 text-sm" data-review-checklist>
          {(data.checklist || []).map((c) => (
            <li key={c.item} className="flex gap-2">
              <span aria-hidden="true">{c.ok === true ? '✓' : c.ok === false ? '✗' : '•'}</span>
              <span><span className="font-semibold">{c.item}</span>{c.ok === false ? ' (missing)' : ''} — {c.detail}</span>
            </li>
          ))}
        </ul>
        <p className="mt-2 text-xs text-charcoal-600">The checklist informs your decision; it never approves anything by itself. Open the course editor to read every lesson and assessment.</p>
      </section>
      {(canApprove || canSendBack) && (
        <section className="border border-taupe-200 bg-white p-5 space-y-2">
          <h3 className="font-serif text-lg font-semibold">Decision</h3>
          <textarea rows={3} value={notes} onChange={(e) => setNotes(e.target.value)} maxLength={5000} aria-label="Review notes"
            placeholder="Notes for the partner (required when asking for changes)" className="w-full border border-taupe-300 px-3 py-2 text-sm" />
          <div className="flex flex-wrap gap-2">
            {canApprove && <button type="button" disabled={busy} onClick={() => act('approve')} className="btn-primary !px-4 !py-2 text-xs disabled:opacity-50"><CheckCircle2 size={14} /> Approve this version</button>}
            {canSendBack && <button type="button" disabled={busy} onClick={() => act('changes')} className="btn-secondary !px-4 !py-2 text-xs disabled:opacity-50"><MessageSquareWarning size={14} /> Request changes</button>}
          </div>
        </section>
      )}
      <section className="border border-taupe-200 bg-white p-5">
        <h3 className="mb-3 font-serif text-lg font-semibold">History</h3>
        <ol className="space-y-1 text-sm text-charcoal-700">
          {[...(data.history || [])].reverse().map((h, i) => (
            <li key={i}>{formatDate(h.at)} · {REVIEW_ACTION_LABELS[h.action] || h.action}{h.by ? ` · ${h.by}` : ''}{h.notes ? ` — ${h.notes}` : ''}
              {h.contentHash && <span className="ml-1 font-mono text-[11px] text-charcoal-600">v{h.contentHash.slice(0, 8)}</span>}</li>
          ))}
        </ol>
      </section>
    </div>
  )
}
