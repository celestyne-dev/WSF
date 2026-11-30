import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { fetchLearningReport } from '../../api/learning'
import AdminPageHeader from '../../components/cms/AdminPageHeader'
import PageLoader from '../../components/ui/PageLoader'
import EmptyState from '../../components/ui/EmptyState'
import { formatDate } from '../../utils/format'

const PERIODS = [7, 30, 90, 365]
const ACCESS_LABEL = {
  free_public: 'Free · public',
  free_registration: 'Free · account required',
  product: 'Premium',
  circle_only: 'WSF Circle',
  external: 'External',
}
const pct = (value) => (value == null ? '—' : `${value}%`)

function Tile({ label, value, hint }) {
  return (
    <div className="border border-taupe-200 bg-white p-4">
      <p className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">{label}</p>
      <p className="mt-1 text-2xl font-semibold text-charcoal">{value}</p>
      {hint && <p className="mt-1 text-xs text-charcoal-600">{hint}</p>}
    </div>
  )
}

// First-party learning statistics from WSF's own records (enrollments,
// progress, attempts, certificates). Aggregates only; nothing here is sent
// to external analytics. Definitions match services/learning_reports.py.
export default function AdminLearningReports() {
  const [days, setDays] = useState(30)
  const [state, setState] = useState({ days: null, data: null, error: null })

  useEffect(() => {
    let active = true
    fetchLearningReport(days)
      .then((data) => active && setState({ days, data, error: null }))
      .catch(() => active && setState({ days, data: null, error: 'We couldn’t load the learning report.' }))
    return () => {
      active = false
    }
  }, [days])

  const header = (
    <AdminPageHeader
      title="Learning reports"
      description="First-party statistics from WSF’s own learning records. Aggregates only — no individual learner data."
      actions={<Link to="/admin/learning" className="btn-secondary !px-4 !py-2 text-xs">&larr; Learning</Link>}
    />
  )
  if (state.error) return <div>{header}<EmptyState title="Something went wrong" description={state.error} /></div>
  if (state.days !== days || !state.data) return <div>{header}<PageLoader /></div>
  const { totals, period, enrollmentsByAccess, weeklyNewEnrollments, popularCourses } = state.data

  return (
    <div>
      {header}
      <div className="mb-6 flex flex-wrap items-center gap-2" role="group" aria-label="Reporting period">
        {PERIODS.map((d) => (
          <button key={d} type="button" aria-pressed={d === days} onClick={() => setDays(d)}
            className={`${d === days ? 'btn-primary' : 'btn-secondary'} !px-3 !py-1.5 text-xs`}>
            Last {d} days
          </button>
        ))}
      </div>

      <h2 className="mb-3 text-xs font-semibold uppercase tracking-wide text-charcoal-600">Last {days} days</h2>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-6">
        <Tile label="New enrollments" value={period.newEnrollments} />
        <Tile label="Active learners" value={period.activeLearners} hint="Completed or opened a lesson, or took the assessment" />
        <Tile label="Completions" value={period.completions} />
        <Tile label="Assessment attempts" value={period.assessmentAttempts} />
        <Tile label="Assessment pass rate" value={pct(period.assessmentPassRate)} hint="Passed attempts ÷ attempts" />
        <Tile label="Certificates issued" value={period.certificatesIssued} />
      </div>

      <h2 className="mb-3 mt-8 text-xs font-semibold uppercase tracking-wide text-charcoal-600">All time</h2>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-6">
        <Tile label="Enrollments" value={totals.enrollments} hint="One per learner per course" />
        <Tile label="Courses started" value={totals.coursesStarted} hint="At least one lesson completed" />
        <Tile label="Completions" value={totals.completions} />
        <Tile label="Completion rate" value={pct(totals.completionRate)} hint="Completions ÷ enrollments" />
        <Tile label="Currently withdrawn" value={totals.withdrawn} />
        <Tile label="Active certificates" value={totals.certificatesIssued} hint={totals.certificatesRevoked ? `${totals.certificatesRevoked} revoked` : null} />
      </div>

      <div className="mt-8 grid grid-cols-1 gap-6 lg:grid-cols-2">
        <section aria-labelledby="by-access" className="border border-taupe-200 bg-white p-5">
          <h2 id="by-access" className="font-serif text-lg font-semibold text-charcoal">Enrollments by access type</h2>
          <table className="mt-3 w-full text-left text-sm">
            <tbody className="divide-y divide-taupe-100">
              {Object.entries(enrollmentsByAccess).map(([key, n]) => (
                <tr key={key}><th scope="row" className="py-2 font-normal text-charcoal-600">{ACCESS_LABEL[key] || key}</th><td className="py-2 text-right font-semibold text-charcoal">{n}</td></tr>
              ))}
            </tbody>
          </table>
        </section>
        <section aria-labelledby="weekly" className="border border-taupe-200 bg-white p-5">
          <h2 id="weekly" className="font-serif text-lg font-semibold text-charcoal">New enrollments by week</h2>
          {weeklyNewEnrollments.length === 0 ? (
            <p className="mt-3 text-sm text-charcoal-600">No new enrollments in this period.</p>
          ) : (
            <table className="mt-3 w-full text-left text-sm">
              <thead className="text-xs uppercase tracking-wide text-charcoal-600"><tr><th className="py-1">Week of</th><th className="py-1 text-right">Enrollments</th></tr></thead>
              <tbody className="divide-y divide-taupe-100">
                {weeklyNewEnrollments.map((w) => (
                  <tr key={w.weekStart}><td className="py-2 text-charcoal">{formatDate(w.weekStart)}</td><td className="py-2 text-right font-semibold text-charcoal">{w.enrollments}</td></tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      </div>

      <section aria-labelledby="popular" className="mt-8 overflow-x-auto border border-taupe-200 bg-white">
        <h2 id="popular" className="px-5 pt-5 font-serif text-lg font-semibold text-charcoal">Most enrolled courses (all time)</h2>
        {popularCourses.length === 0 ? (
          <p className="p-5 text-sm text-charcoal-600">No enrollments yet.</p>
        ) : (
          <table className="mt-3 w-full min-w-[560px] text-left text-sm">
            <thead className="bg-taupe-100 text-xs font-semibold uppercase tracking-wide text-charcoal-600">
              <tr><th className="px-5 py-2">Course</th><th className="px-5 py-2 text-right">Enrollments</th><th className="px-5 py-2 text-right">Completions</th><th className="px-5 py-2 text-right">Completion rate</th></tr>
            </thead>
            <tbody className="divide-y divide-taupe-100">
              {popularCourses.map((c) => (
                <tr key={c.id}>
                  <td className="px-5 py-2"><Link to={`/admin/learning/${c.id}/enrollments`} className="font-medium text-burgundy-600 hover:underline">{c.title}</Link></td>
                  <td className="px-5 py-2 text-right">{c.enrollments}</td>
                  <td className="px-5 py-2 text-right">{c.completions}</td>
                  <td className="px-5 py-2 text-right">{pct(c.completionRate)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  )
}
