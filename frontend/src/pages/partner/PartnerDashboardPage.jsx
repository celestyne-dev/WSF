// Batch D3b: the learning-partner dashboard (Account → Learning partner).
// Everything shown is the organization's own real records, fetched from the
// partner portal API, which enforces membership and role on every request.
// Empty states say so plainly; nothing is ever filled with example figures.
import { useEffect, useState } from 'react'
import { Link, Navigate, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { toast } from 'react-toastify'
import { Download, FileUp, Plus } from 'lucide-react'
import PageLoader from '../../components/ui/PageLoader'
import EmptyState from '../../components/ui/EmptyState'
import useSeo from '../../hooks/useSeo'
import { formatDate } from '../../utils/format'
import { REVIEW_ACTION_LABELS, REVIEW_LABELS, rateLabel } from '../../utils/partnerCourseForm'
import { readTextFile } from '../../utils/contentImport'
import { bpsToPercent } from '../../utils/commerceInput'
import { errorMessage } from '../../api/adminPartners'
import {
  createPartnerProgram, downloadPartnerStatementCsv, fetchMyPartners, fetchPartnerBalances, fetchPartnerOrganization,
  fetchPartnerOverview, fetchPartnerPayouts, fetchPartnerPrograms, fetchPartnerReports, fetchPartnerStatements,
  importPartnerProgram,
} from '../../api/partnerPortal'

// Which tabs each partner role sees (mirrors backend partner_access.CAPABILITIES).
const TABS = [
  { key: 'overview', label: 'Overview', roles: ['owner', 'content_editor', 'finance_viewer', 'reporting_viewer'] },
  { key: 'courses', label: 'Courses', roles: ['owner', 'content_editor', 'reporting_viewer'] },
  { key: 'finance', label: 'Earnings & payouts', roles: ['owner', 'finance_viewer'] },
  { key: 'reports', label: 'Reports', roles: ['owner', 'reporting_viewer', 'finance_viewer'] },
  { key: 'organization', label: 'Organization', roles: ['owner', 'content_editor', 'finance_viewer', 'reporting_viewer'] },
]
const ROLE_LABELS = { owner: 'Owner', content_editor: 'Content editor', finance_viewer: 'Finance viewer', reporting_viewer: 'Reporting viewer' }
const STATUS_LABELS = { approved: 'Approved', active: 'Active', suspended: 'Suspended', terminated: 'Ended' }
const canEditContent = (role) => role === 'owner' || role === 'content_editor'

// Loads `fn()` whenever `deps` change; results for older deps are ignored,
// and the section shows a loader until the current request answers.
function useLoad(fn, deps) {
  const key = deps.join('|')
  const [state, setState] = useState({ key: null, data: undefined, error: null })
  useEffect(() => {
    let active = true
    fn().then((data) => active && setState({ key, data, error: null }))
      .catch((err) => active && setState({ key, data: null, error: errorMessage(err, "Couldn't load this section.") }))
    return () => { active = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key])
  return state.key === key ? state : { data: undefined, error: null }
}

function Panel({ title, children, ...rest }) {
  return (
    <section className="border border-taupe-200 bg-white p-5" {...rest}>
      {title && <h3 className="mb-3 font-serif text-lg font-semibold text-charcoal">{title}</h3>}
      {children}
    </section>
  )
}

function Stat({ label, value }) {
  return (
    <div className="border border-taupe-200 p-3">
      <p className="text-xs uppercase tracking-wide text-charcoal-600">{label}</p>
      <p className="mt-1 font-serif text-2xl font-semibold text-charcoal">{value}</p>
    </div>
  )
}

function Loading({ state, children }) {
  if (state.error) return <p role="alert" className="text-sm text-rose-700">{state.error}</p>
  if (state.data === undefined) return <PageLoader />
  return children(state.data)
}

function Overview({ pid }) {
  const state = useLoad(() => fetchPartnerOverview(pid), [pid])
  return (
    <Loading state={state}>
      {(d) => (
        <div className="space-y-5" data-partner-overview>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Stat label="Drafts" value={d.programs.draft + d.programs.changes_requested} />
            <Stat label="Awaiting WSF review" value={d.programs.submitted} />
            <Stat label="Approved" value={d.programs.approved} />
            <Stat label="Published" value={d.programs.publishedOnSite} />
          </div>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            <Stat label="Enrolments" value={d.enrolled} />
            <Stat label="Completions" value={d.completed} />
            <Stat label="Completion rate" value={rateLabel(d.completionRate, 5)} />
          </div>
          <Panel title="Needs your attention">
            {d.actionItems.length ? (
              <ul className="space-y-2 text-sm">
                {d.actionItems.map((a) => (
                  <li key={`${a.kind}-${a.programId}`}>
                    <Link to={`/account/partner/${pid}/courses/${a.programId}`} className="font-semibold text-burgundy-600 hover:underline">{a.title}</Link>{' '}
                    — {a.kind === 'changes_requested' ? 'WSF asked for changes' : 'draft not yet submitted for review'}
                  </li>
                ))}
              </ul>
            ) : <p className="text-sm text-charcoal-600">Nothing needs your attention right now.</p>}
          </Panel>
          <Panel title="Recent activity">
            {d.recentActivity.length ? (
              <ul className="space-y-1 text-sm text-charcoal-700">
                {d.recentActivity.map((r, i) => <li key={i}>{formatDate(r.at)} · {r.title} · {REVIEW_ACTION_LABELS[r.action] || r.action}</li>)}
              </ul>
            ) : <p className="text-sm text-charcoal-600">No course activity yet.</p>}
          </Panel>
        </div>
      )}
    </Loading>
  )
}

function Courses({ pid, role }) {
  const navigate = useNavigate()
  const [reload, setReload] = useState(0)
  const state = useLoad(() => fetchPartnerPrograms(pid), [pid, reload])
  const [title, setTitle] = useState('')
  const [busy, setBusy] = useState(false)
  const editor = canEditContent(role)

  async function create(e) {
    e.preventDefault()
    if (!title.trim()) return
    setBusy(true)
    try {
      const p = await createPartnerProgram(pid, { title: title.trim() })
      navigate(`/account/partner/${pid}/courses/${p.id}`)
    } catch (err) {
      toast.error(errorMessage(err, "Couldn't create the draft."))
    } finally {
      setBusy(false)
    }
  }

  async function importFile(e) {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    setBusy(true)
    try {
      const document = JSON.parse(await readTextFile(file, 'json'))
      const result = await importPartnerProgram(pid, document)
      toast.success('Imported as a new draft.')
      navigate(`/account/partner/${pid}/courses/${result.program.id}`)
    } catch (err) {
      toast.error(err instanceof SyntaxError ? 'That file is not valid JSON.' : errorMessage(err, "Couldn't import that course."))
      setReload((n) => n + 1)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-5" data-partner-courses>
      {editor && (
        <Panel title="Start a course">
          <form onSubmit={create} className="flex flex-wrap gap-2">
            <input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} placeholder="Course title"
              aria-label="New course title" className="min-w-[220px] flex-1 border border-taupe-300 px-3 py-2 text-sm" />
            <button type="submit" disabled={busy || !title.trim()} className="btn-primary !px-4 !py-2 text-xs disabled:opacity-50"><Plus size={14} /> Create draft</button>
            <label className="btn-secondary cursor-pointer !px-4 !py-2 text-xs">
              <FileUp size={14} /> Import course file (.json)
              <input type="file" accept="application/json,.json" onChange={importFile} className="sr-only" disabled={busy} />
            </label>
          </form>
          <p className="mt-2 text-xs text-charcoal-600">A course stays a private draft until WSF reviews and publishes it. Prices, access and certificates are set by WSF.</p>
        </Panel>
      )}
      <Loading state={state}>
        {(rows) => rows.length ? (
          <table className="w-full border border-taupe-200 text-sm">
            <thead className="bg-cream text-left text-xs uppercase tracking-wide text-charcoal-600">
              <tr><th className="p-2">Course</th><th className="p-2">Status</th><th className="p-2">Lessons</th><th className="p-2">Updated</th></tr>
            </thead>
            <tbody>
              {rows.map((p) => (
                <tr key={p.id} className="border-t border-taupe-200">
                  <td className="p-2"><Link to={`/account/partner/${pid}/courses/${p.id}`} className="font-semibold text-burgundy-600 hover:underline">{p.title}</Link></td>
                  <td className="p-2">{REVIEW_LABELS[p.reviewStatus] || p.reviewStatus}</td>
                  <td className="p-2">{p.lessonCount}</td>
                  <td className="p-2">{p.updatedAt ? formatDate(p.updatedAt) : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : <EmptyState title="No courses yet" description={editor ? 'Create a draft or import a course file to begin.' : 'Your organization has no courses here yet.'} />}
      </Loading>
    </div>
  )
}

function Finance({ pid }) {
  const balances = useLoad(() => fetchPartnerBalances(pid), [pid])
  const payouts = useLoad(() => fetchPartnerPayouts(pid), [pid])
  const statements = useLoad(() => fetchPartnerStatements(pid), [pid])
  return (
    <div className="space-y-5" data-partner-finance>
      <p className="text-xs text-charcoal-600">Amounts come from WSF's partner ledger. KES and USD are kept separately and never added together. Payouts are made manually by WSF and recorded here afterwards.</p>
      <Loading state={balances}>
        {(rows) => (
          <div className="grid gap-3 sm:grid-cols-2">
            {rows.map((b) => (
              <Panel key={b.currency} title={b.currency}>
                <dl className="grid grid-cols-2 gap-1 text-sm">
                  <dt className="text-charcoal-600">Eligible for payout</dt><dd className="text-right font-semibold">{b.eligibleFormatted}</dd>
                  <dt className="text-charcoal-600">Pending (held)</dt><dd className="text-right">{b.pendingFormatted}</dd>
                  <dt className="text-charcoal-600">Reserved for payout</dt><dd className="text-right">{b.reservedFormatted}</dd>
                  <dt className="text-charcoal-600">Outstanding balance</dt><dd className="text-right">{b.outstandingFormatted}</dd>
                  <dt className="text-charcoal-600">Verified sales</dt><dd className="text-right">{b.grossSalesFormatted}</dd>
                  <dt className="text-charcoal-600">Refund adjustments</dt><dd className="text-right">{b.refundAdjustmentsFormatted}</dd>
                  <dt className="text-charcoal-600">Paid to date</dt><dd className="text-right">{b.paidFormatted}</dd>
                </dl>
              </Panel>
            ))}
          </div>
        )}
      </Loading>
      <Panel title="Payout history">
        <Loading state={payouts}>
          {(rows) => rows.length ? (
            <ul className="space-y-1 text-sm">
              {rows.map((p) => <li key={p.id}>{p.amount?.formatted} · {p.status}{p.paidOn ? ` · paid ${formatDate(p.paidOn)}` : ''}{p.externalReference ? ` · ref ${p.externalReference}` : ''}</li>)}
            </ul>
          ) : <p className="text-sm text-charcoal-600">No payouts yet.</p>}
        </Loading>
      </Panel>
      <Panel title="Monthly statements">
        <Loading state={statements}>
          {(rows) => rows.length ? (
            <ul className="space-y-1 text-sm">
              {rows.map((s) => (
                <li key={s.id} className="flex items-center gap-3">
                  <span>{s.period} · {s.currency}</span>
                  <button type="button" onClick={() => downloadPartnerStatementCsv(pid, s).catch(() => toast.error('Download failed.'))}
                    className="inline-flex items-center gap-1 text-xs font-semibold text-burgundy-600"><Download size={12} /> CSV</button>
                </li>
              ))}
            </ul>
          ) : <p className="text-sm text-charcoal-600">No finalized statements yet. WSF finalizes each month's statement after the month ends.</p>}
        </Loading>
      </Panel>
    </div>
  )
}

function Reports({ pid }) {
  const state = useLoad(() => fetchPartnerReports(pid), [pid])
  return (
    <Loading state={state}>
      {(d) => (
        <div className="space-y-5" data-partner-reports>
          <p className="text-xs text-charcoal-600">
            Totals only: no learner names, emails, answers or submissions are shared. Completion rates are shown once a course has {d.smallCohortThreshold} or more learners.
          </p>
          {d.programs.length ? (
            <table className="w-full border border-taupe-200 text-sm">
              <thead className="bg-cream text-left text-xs uppercase tracking-wide text-charcoal-600">
                <tr>
                  <th className="p-2">Course</th><th className="p-2">Enrolled</th><th className="p-2">In progress</th><th className="p-2">Completed</th><th className="p-2">Completion</th>
                  {d.includesFinance && <th className="p-2">Sales, refunds and your earnings</th>}
                </tr>
              </thead>
              <tbody>
                {d.programs.map((p) => (
                  <tr key={p.id} className="border-t border-taupe-200 align-top">
                    <td className="p-2 font-semibold">{p.title}</td>
                    <td className="p-2">{p.enrolled}</td><td className="p-2">{p.inProgress}</td><td className="p-2">{p.completed}</td>
                    <td className="p-2">{rateLabel(p.completionRate, d.smallCohortThreshold)}</td>
                    {d.includesFinance && (
                      <td className="p-2 text-xs">
                        {p.sales.length ? p.sales.map((s) => (
                          <div key={s.currency}>{s.currency}: {s.sales} sales · {s.chargedFormatted} charged · {s.refundsFormatted} refunded · {s.earningsFormatted} your share</div>
                        )) : 'No sales'}
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          ) : <EmptyState title="No courses to report on yet" description="Reports appear once your organization has courses." />}
          <Panel title="Enrolments and completions by month (UTC)">
            {d.trend.some((m) => m.enrolled || m.completed) ? (
              <table className="text-sm">
                <thead className="text-left text-xs text-charcoal-600"><tr><th className="pr-6">Month</th><th className="pr-6">Enrolled</th><th>Completed</th></tr></thead>
                <tbody>{d.trend.map((m) => <tr key={m.month}><td className="pr-6">{m.month}</td><td className="pr-6">{m.enrolled}</td><td>{m.completed}</td></tr>)}</tbody>
              </table>
            ) : <p className="text-sm text-charcoal-600">No enrolments in the last 12 months.</p>}
          </Panel>
          {d.includesFinance && (
            <Panel title="Payouts received">
              <ul className="text-sm">{d.payoutTotals.map((p) => <li key={p.currency}>{p.currency}: {p.paidFormatted}</li>)}</ul>
            </Panel>
          )}
        </div>
      )}
    </Loading>
  )
}

function Organization({ pid }) {
  const state = useLoad(() => fetchPartnerOrganization(pid), [pid])
  return (
    <Loading state={state}>
      {(d) => (
        <div className="space-y-5" data-partner-organization>
          <Panel title={d.organization.name}>
            <p className="text-sm text-charcoal-700">{d.organization.shortDescription || 'No description yet.'}</p>
            <p className="mt-2 text-xs text-charcoal-600">
              Partnership: {STATUS_LABELS[d.status] || d.status} · Your role: {ROLE_LABELS[d.yourRole]} · To change the profile or your team, contact WSF.
            </p>
          </Panel>
          <Panel title="Team">
            <ul className="space-y-1 text-sm">{d.team.map((m, i) => <li key={i}>{m.name || 'Former account'} · {ROLE_LABELS[m.role] || m.role}{m.email ? ` · ${m.email}` : ''}</li>)}</ul>
          </Panel>
          <Panel title="Agreements">
            {d.agreements.length ? (
              <ul className="space-y-2 text-sm">
                {d.agreements.map((a) => (
                  <li key={`${a.reference}-${a.version}`}>
                    <span className="font-semibold">{a.reference} v{a.version}</span> · {a.status} · from {a.effectiveFrom || '—'}{a.effectiveTo ? ` to ${a.effectiveTo}` : ''} · {a.currencies.join(', ')}
                    {a.partnerShareBps != null && <span> · your share {bpsToPercent(a.partnerShareBps)}%</span>}
                    {a.programmes.length > 0 && <div className="text-xs text-charcoal-600">Courses: {a.programmes.join(', ')}</div>}
                  </li>
                ))}
              </ul>
            ) : <p className="text-sm text-charcoal-600">No approved agreement yet. WSF will share it here once it is signed and approved.</p>}
          </Panel>
        </div>
      )}
    </Loading>
  )
}

export function PartnerPortalHome() {
  useSeo({ title: 'Learning partner | Women Shaping Futures', robots: 'noindex, nofollow' })
  const state = useLoad(() => fetchMyPartners(), [])
  return (
    <Loading state={state}>
      {(rows) => {
        if (rows.length === 1) return <Navigate to={`/account/partner/${rows[0].partnerId}`} replace />
        if (!rows.length) return <EmptyState title="You're not a member of a learning partner" description="If your organization partners with WSF, ask WSF to add you to its team." />
        return (
          <ul className="space-y-2">
            {rows.map((p) => (
              <li key={p.partnerId}><Link to={`/account/partner/${p.partnerId}`} className="font-semibold text-burgundy-600 hover:underline">{p.name}</Link> · {ROLE_LABELS[p.role]}</li>
            ))}
          </ul>
        )
      }}
    </Loading>
  )
}

export default function PartnerDashboardPage() {
  const { partnerId } = useParams()
  const [params, setParams] = useSearchParams()
  useSeo({ title: 'Learning partner | Women Shaping Futures', robots: 'noindex, nofollow' })
  const mine = useLoad(() => fetchMyPartners(), [])
  if (mine.error) return <p role="alert" className="text-sm text-rose-700">{mine.error}</p>
  if (mine.data === undefined) return <PageLoader />
  const membership = mine.data.find((m) => String(m.partnerId) === String(partnerId))
  if (!membership) return <EmptyState title="Not found" description="This learning partner isn't one of yours." />
  const tabs = TABS.filter((t) => t.roles.includes(membership.role))
  const tab = tabs.find((t) => t.key === params.get('tab'))?.key || tabs[0].key
  return (
    <div className="space-y-5" data-partner-dashboard>
      <div>
        <p className="eyebrow">Learning partner</p>
        <h2 className="mt-1 font-serif text-2xl font-semibold text-charcoal">{membership.name}</h2>
        <p className="text-sm text-charcoal-600">{ROLE_LABELS[membership.role]} · Partnership {STATUS_LABELS[membership.status] || membership.status}</p>
        {membership.status !== 'active' && membership.status !== 'approved' && (
          <p className="mt-2 border border-amber-300 bg-amber-50 p-2 text-sm text-amber-900" role="status">The partnership is {STATUS_LABELS[membership.status]?.toLowerCase() || membership.status}: records stay readable, but courses can't be edited.</p>
        )}
      </div>
      <div role="tablist" aria-label="Partner sections" className="flex flex-wrap gap-1 border-b border-taupe-200">
        {tabs.map((t) => (
          <button key={t.key} type="button" role="tab" aria-selected={tab === t.key} onClick={() => setParams({ tab: t.key })}
            className={`-mb-px border-b-2 px-3 py-2 text-sm font-semibold ${tab === t.key ? 'border-burgundy-600 text-burgundy-600' : 'border-transparent text-charcoal-600 hover:text-charcoal'}`}>
            {t.label}
          </button>
        ))}
      </div>
      <div role="tabpanel">
        {tab === 'overview' && <Overview pid={partnerId} />}
        {tab === 'courses' && <Courses pid={partnerId} role={membership.role} />}
        {tab === 'finance' && <Finance pid={partnerId} />}
        {tab === 'reports' && <Reports pid={partnerId} />}
        {tab === 'organization' && <Organization pid={partnerId} />}
      </div>
    </div>
  )
}
