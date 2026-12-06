import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { toast } from 'react-toastify'
import { createPartner, errorMessage, fetchPartners, fetchProgramReconciliation, searchOrganizations } from '../../api/adminPartners'
import { PARTNER_MODELS, PARTNER_STATUS_LABELS } from '../../constants/partners'

// Studio > Revenue > Learning partners. A partner record turns a public
// Organization into an approved commercial learning partner. The listing
// alone grants nothing: rights come from status, members and an ACTIVE
// agreement (see BATCH_D_ARCHITECTURE.md).
const field = 'border border-taupe-300 bg-white px-3 py-2 text-sm'

function NewPartner({ onCreated }) {
  const [query, setQuery] = useState('')
  const [orgs, setOrgs] = useState([])
  const [orgId, setOrgId] = useState('')
  const [model, setModel] = useState('hosted')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    const t = setTimeout(() => { searchOrganizations(query).then(setOrgs).catch(() => setOrgs([])) }, 250)
    return () => clearTimeout(t)
  }, [query])

  async function submit(e) {
    e.preventDefault()
    if (!orgId) return
    setBusy(true)
    try {
      const partner = await createPartner({ organizationId: Number(orgId), partnershipModel: model })
      toast.success('Partner record created as an inquiry.')
      onCreated(partner)
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }
  return (
    <form onSubmit={submit} className="grid gap-3 border border-taupe-200 bg-white p-4 sm:grid-cols-4" aria-label="New partner">
      <label className="text-sm sm:col-span-1">
        <span className="mb-1 block text-xs text-charcoal-600">Find organization</span>
        <input className={`${field} w-full`} value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search by name" />
      </label>
      <label className="text-sm sm:col-span-1">
        <span className="mb-1 block text-xs text-charcoal-600">Organization</span>
        <select className={`${field} w-full`} value={orgId} onChange={(e) => setOrgId(e.target.value)} required>
          <option value="">Choose…</option>
          {orgs.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
        </select>
      </label>
      <label className="text-sm sm:col-span-1">
        <span className="mb-1 block text-xs text-charcoal-600">Partnership model</span>
        <select className={`${field} w-full`} value={model} onChange={(e) => setModel(e.target.value)}>
          {PARTNER_MODELS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
      </label>
      <div className="flex items-end">
        <button type="submit" className="btn-primary w-full !py-2 text-sm" disabled={busy || !orgId}>Create partner record</button>
      </div>
      <p className="text-xs text-charcoal-600 sm:col-span-4">The organization must already exist under People → Organizations. A new partner starts as an inquiry and has no publishing, sales or payout rights.</p>
    </form>
  )
}

function ProgramReconciliation() {
  const [rows, setRows] = useState(null)
  useEffect(() => { fetchProgramReconciliation().then(setRows).catch(() => setRows([])) }, [])
  const flagged = (rows || []).filter((r) => r.issues.length)
  if (!rows || flagged.length === 0) return null
  return (
    <section className="border border-taupe-200 bg-white p-4" aria-label="Partner programmes to review">
      <h2 className="font-serif text-xl text-charcoal">Partner programmes to review</h2>
      <p className="mt-1 text-xs text-charcoal-600">Nothing here was changed automatically; existing learners keep their access until the owner decides.</p>
      <ul className="mt-3 divide-y divide-taupe-200 text-sm">
        {flagged.map((r) => (
          <li key={r.programId} className="py-2">
            <strong>{r.title}</strong> <span className="text-charcoal-500">· {r.organization} · {r.accessType} · {r.status}</span>
            <ul className="mt-1 list-disc pl-5 text-xs text-charcoal-600">{r.issues.map((i) => <li key={i}>{i}</li>)}</ul>
          </li>
        ))}
      </ul>
    </section>
  )
}

export default function AdminPartners() {
  const [rows, setRows] = useState(null)
  const [status, setStatus] = useState('')
  const [adding, setAdding] = useState(false)
  const navigate = useNavigate()
  useEffect(() => { fetchPartners({ status }).then(setRows).catch(() => setRows(false)) }, [status])

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="font-serif text-3xl text-charcoal">Learning partners</h1>
          <p className="mt-1 max-w-2xl text-sm text-charcoal-600">Commercial learning partners, their team members and versioned agreements. Commercial terms are entered here only once they are agreed in writing; nothing is filled in for you.</p>
        </div>
        <div className="flex gap-2">
          <label className="text-sm">
            <span className="sr-only">Filter by status</span>
            <select className={field} value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="">All statuses</option>
              {Object.entries(PARTNER_STATUS_LABELS).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          </label>
          <button type="button" className="btn-secondary !py-2 text-sm" onClick={() => setAdding((v) => !v)}>{adding ? 'Close' : 'New partner'}</button>
        </div>
      </div>
      {adding && <NewPartner onCreated={(p) => navigate(`/admin/partners/${p.id}`)} />}
      <ProgramReconciliation />
      {rows === null && <p className="text-sm text-charcoal-600">Loading…</p>}
      {rows === false && <p className="text-sm text-burgundy-700">Couldn&apos;t load partners.</p>}
      {Array.isArray(rows) && rows.length === 0 && (
        <p className="border border-dashed border-taupe-300 bg-white p-6 text-sm text-charcoal-600">No learning partners yet. Create one from an existing organization when a partnership has been agreed.</p>
      )}
      {Array.isArray(rows) && rows.length > 0 && (
        <div className="overflow-x-auto border border-taupe-200 bg-white">
          <table className="w-full text-left text-sm">
            <thead className="bg-taupe-100 text-xs uppercase tracking-wide text-charcoal-600">
              <tr><th className="px-3 py-2">Organization</th><th className="px-3 py-2">Model</th><th className="px-3 py-2">Status</th><th className="px-3 py-2">Agreement</th><th className="px-3 py-2">Currencies</th></tr>
            </thead>
            <tbody>
              {rows.map((p) => (
                <tr key={p.id} className="border-t border-taupe-200">
                  <td className="px-3 py-2"><Link className="text-burgundy-700 underline" to={`/admin/partners/${p.id}`}>{p.organization.name}</Link></td>
                  <td className="px-3 py-2">{PARTNER_MODELS.find(([v]) => v === p.partnershipModel)?.[1]}</td>
                  <td className="px-3 py-2">{PARTNER_STATUS_LABELS[p.status]}</td>
                  <td className="px-3 py-2">{p.contractStatus === 'none' ? 'None' : p.contractStatus}</td>
                  <td className="px-3 py-2">{p.currencies.join(', ') || '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
