import { useEffect, useState } from 'react'
import { useSelector } from 'react-redux'
import { toast } from 'react-toastify'
import {
  changeSponsorshipStatus, createSponsorship, deleteSponsorship, fetchSponsorshipReport, fetchSponsorships,
  updateSponsorship,
} from '../../api/adminSponsorships'
import { errorMessage } from '../../api/adminPartners'
import { fetchSponsors } from '../../api/sponsors'
import { fetchAdminLearningPrograms } from '../../api/learning'
import { fetchAdminLearningPaths } from '../../api/learningPaths'
import { fetchDiscountCodes } from '../../api/adminCommerce'
import MediaPicker from '../../components/cms/MediaPicker'
import { hasPermission } from '../../utils/permissions'
import {
  LABELS_BY_MODEL, SPONSORSHIP_MODELS, reportValue, sponsorshipFormToPayload, sponsorshipToForm,
} from '../../utils/sponsorshipForm'

// Batch D6b: Studio > Partnerships > Programme sponsorships. A sponsorship
// acknowledges a Sponsor campaign on a course or path. It never changes a
// price, access, Circle or Lifetime eligibility or certificates, and gives
// the sponsor no Studio access or learner data. Subsidised access works only
// through an existing discount code that finance staff link here.
const field = 'w-full border border-taupe-300 px-3 py-2 text-sm focus:border-burgundy-500 focus:outline-none'
const STATE_LABEL = {
  draft: 'Draft', live: 'Live', scheduled: 'Scheduled', expired: 'Expired (hidden)', sponsor_inactive: 'Sponsor not active (hidden)',
  ended: 'Ended', withdrawn: 'Withdrawn',
}
const MODEL_LABEL = Object.fromEntries(SPONSORSHIP_MODELS)

function Field({ label, error, children, hint }) {
  return (
    <label className="block text-sm">
      <span className="font-semibold text-charcoal">{label}</span>
      <div className="mt-1">{children}</div>
      {hint && <span className="mt-1 block text-xs text-charcoal-600">{hint}</span>}
      {error && <span className="mt-1 block text-xs text-red-700">{error}</span>}
    </label>
  )
}

function Editor({ initial, options, canLinkCode, onSaved, onCancel }) {
  const status = initial?.status || 'draft'
  const locked = status !== 'draft'
  const [form, setForm] = useState(() => sponsorshipToForm(initial))
  const [errors, setErrors] = useState({})
  const [saving, setSaving] = useState(false)
  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }))
  const labels = LABELS_BY_MODEL[form.sponsorshipModel] || []

  async function save() {
    const { errors: errs, body } = sponsorshipFormToPayload(form, { status, canLinkCode })
    setErrors(errs)
    if (Object.keys(errs).length) return
    setSaving(true)
    try {
      const saved = initial ? await updateSponsorship(initial.id, body) : await createSponsorship(body)
      toast.success('Sponsorship saved')
      onSaved(saved)
    } catch (err) {
      toast.error(errorMessage(err, "Couldn't save the sponsorship."))
    } finally {
      setSaving(false)
    }
  }

  const targets = form.targetType === 'path' ? options.paths : options.programs
  return (
    <div className="space-y-4 border border-taupe-200 bg-white p-5">
      <h2 className="font-serif text-xl font-semibold">{initial ? 'Edit sponsorship' : 'New sponsorship'}</h2>
      {locked && (
        <p className="bg-cream-50 p-3 text-sm text-charcoal-700">
          The approved details of an activated sponsorship are kept as they were. Only the end date and the reporting
          permission can still change.
        </p>
      )}
      <div className="grid gap-4 md:grid-cols-2">
        <Field label="Sponsor (campaign)" error={errors.sponsorId}>
          <select className={field} value={form.sponsorId} disabled={locked} onChange={(e) => set('sponsorId', e.target.value)}>
            <option value="">Choose…</option>
            {options.sponsors.map((s) => <option key={s.id} value={s.id}>{s.campaignName} ({s.status})</option>)}
          </select>
        </Field>
        <Field label="Sponsored" error={errors.targetId}>
          <div className="flex gap-2">
            <select className={`${field} !w-36`} value={form.targetType} disabled={locked}
              onChange={(e) => { set('targetType', e.target.value); set('targetId', '') }}>
              <option value="program">Programme</option>
              <option value="path">Learning path</option>
            </select>
            <select className={field} value={form.targetId} disabled={locked} onChange={(e) => set('targetId', e.target.value)}>
              <option value="">Choose…</option>
              {targets.map((t) => <option key={t.id} value={t.id}>{t.title}</option>)}
            </select>
          </div>
        </Field>
        <Field label="Agreement reference" error={errors.reference} hint="The signed sponsorship agreement's reference. No amounts are stored here.">
          <input className={field} value={form.reference} disabled={locked} onChange={(e) => set('reference', e.target.value)} />
        </Field>
        <Field label="Arrangement">
          <select className={field} value={form.sponsorshipModel} disabled={locked}
            onChange={(e) => {
              const model = e.target.value
              set('sponsorshipModel', model)
              if (!(LABELS_BY_MODEL[model] || []).includes(form.acknowledgementLabel)) set('acknowledgementLabel', LABELS_BY_MODEL[model][0])
            }}>
            {SPONSORSHIP_MODELS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
        </Field>
        <Field label="Public wording" error={errors.acknowledgementLabel}
          hint="Use only the wording that matches the approved arrangement. A sponsor is never presented as author, endorser or accreditor.">
          <select className={field} value={form.acknowledgementLabel} disabled={locked} onChange={(e) => set('acknowledgementLabel', e.target.value)}>
            {labels.map((l) => <option key={l} value={l}>{l}</option>)}
          </select>
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Starts on">
            <input type="date" className={field} value={form.startsOn} disabled={locked} onChange={(e) => set('startsOn', e.target.value)} />
          </Field>
          <Field label="Ends on" error={errors.endsOn}>
            <input type="date" className={field} value={form.endsOn} onChange={(e) => set('endsOn', e.target.value)} />
          </Field>
        </div>
      </div>
      <Field label="Approved acknowledgement (optional)">
        <textarea className={field} rows={2} maxLength={500} value={form.acknowledgementText} disabled={locked}
          onChange={(e) => set('acknowledgementText', e.target.value)} />
      </Field>
      <Field label="Approved disclosure" hint="Required before activation. Shown with the acknowledgement.">
        <textarea className={field} rows={2} maxLength={1000} value={form.disclosureText} disabled={locked}
          onChange={(e) => set('disclosureText', e.target.value)} />
      </Field>
      {!locked && <MediaPicker label="Approved logo (optional; defaults to the sponsor's logo)" value={form.logo} onChange={(m) => set('logo', m)} aspect={3 / 2} />}
      <div className="grid gap-4 md:grid-cols-2">
        <Field label="Terms summary (internal)">
          <textarea className={field} rows={3} value={form.termsSummary} disabled={locked} onChange={(e) => set('termsSummary', e.target.value)} />
        </Field>
        <Field label="Approved access arrangement (internal)">
          <textarea className={field} rows={3} value={form.accessArrangement} disabled={locked} onChange={(e) => set('accessArrangement', e.target.value)} />
        </Field>
      </div>
      {form.sponsorshipModel === 'subsidised_access' && (
        canLinkCode ? (
          <Field label="Linked discount code" hint="Must be limited to the sponsored courses. It then works only while this sponsorship is live and Sponsored discount codes are switched on.">
            <select className={field} value={form.discountCodeId} disabled={locked} onChange={(e) => set('discountCodeId', e.target.value)}>
              <option value="">None</option>
              {options.codes.map((c) => <option key={c.id} value={c.id}>{c.code} · {c.label}</option>)}
            </select>
          </Field>
        ) : (
          <p className="text-xs text-charcoal-600">Finance staff link the discount code for subsidised access.</p>
        )
      )}
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={form.reportingPermitted} onChange={(e) => set('reportingPermitted', e.target.checked)} />
        The agreement allows sharing the aggregate report with the sponsor
      </label>
      <div className="flex gap-2">
        <button type="button" className="btn-primary" disabled={saving} onClick={save}>{saving ? 'Saving…' : 'Save'}</button>
        <button type="button" className="btn-secondary" onClick={onCancel}>Cancel</button>
      </div>
    </div>
  )
}

function Report({ sponsorship, onClose }) {
  const [report, setReport] = useState(null)
  useEffect(() => {
    let live = true
    fetchSponsorshipReport(sponsorship.id).then((r) => { if (live) setReport(r) })
      .catch((err) => toast.error(errorMessage(err, "Couldn't load the report.")))
    return () => { live = false }
  }, [sponsorship.id])
  if (!report) return null
  const t = report.smallGroupThreshold
  const rows = [...report.programs, { programId: 'total', title: 'Total', ...report.total }]
  return (
    <div className="border border-taupe-200 bg-white p-5" data-testid="sponsorship-report">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="font-serif text-xl font-semibold">Aggregate report</h2>
          <p className="text-sm text-charcoal-600">
            Enrolments from {report.period.from} to {report.period.to}. Counts below {t} are withheld; no learner is listed.
            {report.reportingPermitted ? ' The agreement allows sharing this report with the sponsor.' : ' Sharing with the sponsor is not permitted by the agreement.'}
          </p>
        </div>
        <button type="button" className="btn-secondary" onClick={onClose}>Close</button>
      </div>
      <table className="mt-4 w-full text-sm">
        <thead><tr className="text-left text-xs uppercase text-charcoal-600">
          <th className="py-1">Programme</th><th>Enrolled</th><th>Completed</th><th>In progress</th><th>Active in period</th><th>Completion rate</th>
        </tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.programId} className="border-t border-taupe-200">
              <td className="py-1.5">{r.title}</td>
              <td>{reportValue(r.enrolled, t)}</td><td>{reportValue(r.completed, t)}</td>
              <td>{reportValue(r.inProgress, t)}</td><td>{reportValue(r.engaged, t)}</td>
              <td>{r.completionRate === null ? 'withheld' : `${r.completionRate}%`}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {report.sponsoredCode && <p className="mt-3 text-sm">Sponsored code uses: {reportValue(report.sponsoredCode.redemptions, t)}</p>}
    </div>
  )
}

export default function AdminSponsorships() {
  const permissions = useSelector((s) => s.auth.user?.permissions)
  const canLinkCode = hasPermission({ permissions }, 'finance.manage')
  const [items, setItems] = useState(null)
  const [options, setOptions] = useState({ sponsors: [], programs: [], paths: [], codes: [] })
  const [editing, setEditing] = useState(null) // null | 'new' | sponsorship
  const [reporting, setReporting] = useState(null)

  const load = () => fetchSponsorships().then(setItems).catch((err) => toast.error(errorMessage(err, "Couldn't load sponsorships.")))
  useEffect(() => {
    load()
    Promise.all([
      fetchSponsors({ per_page: 100 }).then((r) => r.items || []).catch(() => []),
      fetchAdminLearningPrograms({ pageSize: 100 }).then((r) => r.items || []).catch(() => []),
      fetchAdminLearningPaths().then((r) => (Array.isArray(r) ? r : r?.items || [])).catch(() => []),
      canLinkCode ? fetchDiscountCodes().catch(() => []) : Promise.resolve([]),
    ]).then(([sponsors, programs, paths, codes]) => setOptions({ sponsors, programs, paths, codes: codes || [] }))
  }, [canLinkCode])

  async function status(s, to) {
    let reason
    if (to !== 'active') {
      reason = window.prompt(to === 'ended' ? 'Why is this sponsorship ending?' : 'Why is it withdrawn?')
      if (!reason) return
    }
    try {
      await changeSponsorshipStatus(s.id, to, reason)
      toast.success(to === 'active' ? 'Sponsorship activated' : 'Sponsorship closed; its record is kept')
      load()
    } catch (err) {
      toast.error(errorMessage(err, "Couldn't change the status."))
    }
  }

  async function remove(s) {
    if (!window.confirm('Delete this draft sponsorship?')) return
    try {
      await deleteSponsorship(s.id)
      load()
    } catch (err) {
      toast.error(errorMessage(err, "Couldn't delete it."))
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-serif text-3xl font-semibold">Programme sponsorships</h1>
          <p className="mt-1 max-w-2xl text-sm text-charcoal-600">
            Acknowledge a sponsor campaign on a course or learning path. Sponsorship never changes prices, access,
            Circle or Lifetime eligibility or certificates, and gives the sponsor no Studio access or learner data.
          </p>
        </div>
        {!editing && <button type="button" className="btn-primary" onClick={() => setEditing('new')}>New sponsorship</button>}
      </div>
      {editing && (
        <Editor initial={editing === 'new' ? null : editing} options={options} canLinkCode={canLinkCode}
          onSaved={() => { setEditing(null); load() }} onCancel={() => setEditing(null)} />
      )}
      {reporting && <Report sponsorship={reporting} onClose={() => setReporting(null)} />}
      {items === null ? <p className="text-sm text-charcoal-600">Loading…</p> : items.length === 0 ? (
        <p className="text-sm text-charcoal-600">No programme sponsorships yet.</p>
      ) : (
        <table className="w-full border border-taupe-200 bg-white text-sm">
          <thead><tr className="bg-cream-50 text-left text-xs uppercase text-charcoal-600">
            <th className="p-2">Sponsor</th><th>Sponsored</th><th>Arrangement</th><th>Dates</th><th>State</th><th className="p-2" />
          </tr></thead>
          <tbody>
            {items.map((s) => (
              <tr key={s.id} className="border-t border-taupe-200 align-top">
                <td className="p-2">
                  <div className="font-semibold">{s.sponsor.name}</div>
                  <div className="text-xs text-charcoal-600">{s.acknowledgementLabel} · {s.reference}</div>
                </td>
                <td className="py-2">{s.target.title}<div className="text-xs text-charcoal-600">{s.target.type === 'path' ? 'Learning path' : 'Programme'}</div></td>
                <td className="py-2">{MODEL_LABEL[s.sponsorshipModel]}{s.discountCode && <div className="text-xs">Code {s.discountCode.code}</div>}</td>
                <td className="py-2 text-xs">{s.startsOn || '—'} → {s.endsOn || 'open'}</td>
                <td className="py-2">
                  {STATE_LABEL[s.state] || s.state}
                  {s.problems?.length > 0 && <ul className="mt-1 list-disc pl-4 text-xs text-red-700">{s.problems.map((p) => <li key={p}>{p}</li>)}</ul>}
                </td>
                <td className="space-x-2 whitespace-nowrap p-2 text-right text-xs">
                  {['draft', 'active'].includes(s.status) && <button type="button" className="font-semibold text-burgundy-600" onClick={() => setEditing(s)}>Edit</button>}
                  {s.status === 'draft' && <button type="button" className="font-semibold text-burgundy-600" onClick={() => status(s, 'active')}>Activate</button>}
                  {s.status === 'draft' && <button type="button" className="text-charcoal-600" onClick={() => remove(s)}>Delete</button>}
                  {s.status === 'active' && <button type="button" className="text-charcoal-600" onClick={() => status(s, 'ended')}>End</button>}
                  {['draft', 'active'].includes(s.status) && <button type="button" className="text-charcoal-600" onClick={() => status(s, 'withdrawn')}>Withdraw</button>}
                  {s.status !== 'draft' && <button type="button" className="font-semibold text-burgundy-600" onClick={() => setReporting(s)}>Report</button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}
