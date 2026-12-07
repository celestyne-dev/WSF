import { useCallback, useEffect, useState } from 'react'
import { useSelector } from 'react-redux'
import { Link } from 'react-router-dom'
import { toast } from 'react-toastify'
import {
  errorMessage, fetchCommerceReport, fetchPartners, fetchReconciliation, fetchSales, fetchSettlements, fetchSettlementsDue,
  previewSettlement, recordSettlement, saleAction,
} from '../../api/adminPartners'
import { hasPermission } from '../../utils/permissions'
import { minorToInput, toMinor } from '../../utils/commerceInput'
import { cell, checkLabel, isoDay, KIND_LABELS, monthStart, REPORT_ROWS, SETTLEMENT_ROWS } from '../../utils/commerceReport'

// Studio > Revenue > Finance (simplified Batch D): verified sales by
// currency, refunds, partner allocations, affiliate commissions, settlement
// status and a read-only reconciliation check. WSF never moves money from
// here: a settlement is recorded after it was paid outside the platform.
// What is owed is derived from verified sales; there is no ledger. The
// activation switches live in Settings > Commerce. Amounts arrive
// server-formatted; inputs are parsed into integer minor units.
const field = 'border border-taupe-300 bg-white px-3 py-2 text-sm'
const TABS = [['report', 'Overview'], ['sales', 'Sales'], ['settlements', 'Settlements'], ['reconciliation', 'Reconciliation']]
const PAYSTACK_DASHBOARD = 'https://dashboard.paystack.com/'
const listOf = (data) => (Array.isArray(data) ? data : data?.items || [])
async function attempt(fn, ok, after) {
  try {
    await fn()
    if (ok) toast.success(ok)
    after?.()
    return true
  } catch (err) {
    toast.error(errorMessage(err))
    return false
  }
}

function askMinor(label, currency) {
  const text = window.prompt(`${label} (${currency}, e.g. 1250.00):`)
  if (text == null) return undefined
  const minor = toMinor(text, currency)
  if (minor === null) {
    toast.error(`Enter a ${currency} amount with at most 2 decimals.`)
    return undefined
  }
  return minor
}

function Filters({ partners, value, onChange, extra }) {
  return (
    <div className="flex flex-wrap items-end gap-2">
      <label className="text-sm">
        <span className="mb-1 block text-xs text-charcoal-600">Partner</span>
        <select className={field} value={value.partnerId} onChange={(e) => onChange({ ...value, partnerId: e.target.value })}>
          <option value="">All partners</option>
          {partners.map((p) => <option key={p.id} value={p.id}>{p.organization.name}</option>)}
        </select>
      </label>
      <label className="text-sm">
        <span className="mb-1 block text-xs text-charcoal-600">Currency</span>
        <select className={field} value={value.currency} onChange={(e) => onChange({ ...value, currency: e.target.value })}>
          <option value="">KES and USD</option><option value="KES">KES</option><option value="USD">USD</option>
        </select>
      </label>
      {extra}
    </div>
  )
}

function SalesTab({ partners, canManage }) {
  const [filters, setFilters] = useState({ partnerId: '', currency: '', held: '' })
  const [rows, setRows] = useState(null)
  const load = useCallback(() => fetchSales(filters).then((d) => setRows(listOf(d))).catch(() => setRows(false)), [filters])
  useEffect(() => { load() }, [load])

  async function act(sale, action) {
    const cur = sale.currency
    if (action === 'fee' || action === 'tax') {
      const amountMinor = askMinor(`Actual ${action === 'fee' ? 'processing fee' : 'tax'} on ${sale.paymentReference}`, cur)
      if (amountMinor === undefined) return
      const reference = window.prompt('Source document reference (optional):') || ''
      return attempt(() => saleAction(sale.id, action, { amountMinor, reference }), 'Recorded.', load)
    }
    if (action === 'refund' || action === 'chargeback') {
      const amountMinor = askMinor(`${action === 'refund' ? 'Refunded' : 'Charged-back'} amount (refundable ${sale.refundable.formatted})`, cur)
      if (amountMinor === undefined) return
      const externalReference = window.prompt('Paystack / bank reference for this event:')
      if (!externalReference) return
      const reason = window.prompt('Reason:') || ''
      if (!window.confirm(`Record a ${action} of ${cur} ${minorToInput(amountMinor, cur)} against ${sale.paymentReference}? This only records it; no money is moved.`)) return
      const body = { kind: action, amountMinor, externalReference, reason }
      if (action === 'refund' && amountMinor === sale.refundable.minor) {
        // A full refund may also end the buyer's course access (their progress is kept).
        body.revokeAccess = window.confirm('This is a full refund. Also end the buyer\'s access to the course? (OK = end access, Cancel = keep access)')
      }
      return attempt(() => saleAction(sale.id, 'adjustments', body), 'Recorded.', load)
    }
    if (action === 'won' || action === 'lost') {
      if (!window.confirm(`Mark the dispute on ${sale.paymentReference} as ${action}?`)) return
      return attempt(() => saleAction(sale.id, 'dispute', { outcome: action }), 'Dispute resolved.', load)
    }
  }
  return (
    <div className="space-y-3">
      <Filters partners={partners} value={filters} onChange={setFilters} extra={(
        <label className="inline-flex items-center gap-1 text-sm">
          <input type="checkbox" checked={filters.held === '1'} onChange={(e) => setFilters({ ...filters, held: e.target.checked ? '1' : '' })} /> Still in holding period
        </label>
      )} />
      {rows === null && <p className="text-sm text-charcoal-600">Loading…</p>}
      {rows === false && <p className="text-sm text-burgundy-700">Couldn&apos;t load sales.</p>}
      {Array.isArray(rows) && rows.length === 0 && <p className="text-sm text-charcoal-600">No verified partner sales yet.</p>}
      {Array.isArray(rows) && rows.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-taupe-100 text-xs uppercase text-charcoal-600">
              <tr><th className="px-2 py-2">Reference</th><th className="px-2 py-2">Partner / program</th><th className="px-2 py-2">Charged</th><th className="px-2 py-2">Partner allocation</th><th className="px-2 py-2">Fee / tax</th><th className="px-2 py-2">Dispute</th>{canManage && <th className="px-2 py-2">Record</th>}</tr>
            </thead>
            <tbody>
              {rows.map((s) => (
                <tr key={s.id} className="border-t border-taupe-200 align-top">
                  <td className="px-2 py-2 font-mono text-xs">{s.paymentReference}<br /><span className="font-sans text-charcoal-500">{s.agreementReference} v{s.agreementVersion}</span></td>
                  <td className="px-2 py-2">{s.partnerName}<br /><span className="text-charcoal-500">{s.program.title}</span></td>
                  <td className="px-2 py-2">{s.charged.formatted}{s.discount.minor > 0 && <span className="block text-xs text-charcoal-500">after {s.discount.formatted} discount</span>}</td>
                  <td className="px-2 py-2">{s.partnerEarnings.formatted}
                    <span className="block text-xs text-charcoal-500">
                      {s.settlementMethod !== 'manual' ? 'settled by Paystack split'
                        : s.recoveryDue ? `recover ${s.currency} ${minorToInput(-s.owed.minor, s.currency)}`
                          : s.owed.minor > 0 ? `unsettled ${s.owed.formatted}${s.holdReason ? ` (${s.holdReason.replace(/_/g, ' ')})` : ''}` : 'settled'}
                    </span>
                  </td>
                  <td className="px-2 py-2 text-xs">fee {s.fee ? s.fee.formatted : s.feeStatus.replace('_', ' ')}<br />tax {s.tax ? s.tax.formatted : s.taxStatus.replace('_', ' ')}</td>
                  <td className="px-2 py-2">{s.disputeStatus}</td>
                  {canManage && (
                    <td className="px-2 py-2">
                      <select aria-label={`Record for ${s.paymentReference}`} className="border border-taupe-300 px-1 py-1 text-xs" value=""
                        onChange={(e) => act(s, e.target.value)}>
                        <option value="">Choose…</option>
                        {s.feeStatus === 'unknown' && <option value="fee">Actual fee</option>}
                        {s.taxStatus === 'unknown' && <option value="tax">Actual tax</option>}
                        {s.refundable.minor > 0 && <option value="refund">Refund</option>}
                        {s.disputeStatus === 'none' && s.refundable.minor > 0 && <option value="chargeback">Chargeback</option>}
                        {s.disputeStatus === 'open' && <option value="won">Dispute won</option>}
                        {s.disputeStatus === 'open' && <option value="lost">Dispute lost</option>}
                      </select>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="text-xs text-charcoal-500">Recording a refund or chargeback only records it and recalculates what the partner is owed. Refunds are executed in Paystack by an authorised person, never from here. Paystack keeps its processing fee on a refund.</p>
    </div>
  )
}

function SettlementForm({ due, onDone }) {
  const [preview, setPreview] = useState(null)
  const [error, setError] = useState('')
  const [form, setForm] = useState({ externalReference: '', paidOn: isoDay(), paymentMethod: '', note: '', confirmed: false })
  const { partyType, partyId, currency } = due
  useEffect(() => {
    previewSettlement({ party_type: partyType, party_id: partyId, currency })
      .then(setPreview).catch((err) => setError(errorMessage(err)))
  }, [partyType, partyId, currency])
  if (error) return <p role="alert" className="text-sm text-burgundy-700">{error}</p>
  if (!preview) return <p className="text-sm text-charcoal-600">Loading…</p>
  const amount = `${preview.currency} ${minorToInput(preview.amountMinor, preview.currency)}`
  if (!preview.kind) return <p className="text-sm text-charcoal-600">Nothing to settle right now{preview.heldCount > 0 ? ` (${preview.heldCount} record(s) still held)` : ''}.</p>
  const recovery = preview.kind === 'recovery'
  return (
    <form className="mt-2 space-y-2 border border-taupe-200 p-3 text-sm" aria-label="Record settlement"
      onSubmit={(e) => {
        e.preventDefault()
        attempt(() => recordSettlement({
          partyType: due.partyType, partyId: due.partyId, currency: due.currency,
          externalReference: form.externalReference, paidOn: form.paidOn, paymentMethod: form.paymentMethod || undefined,
          note: form.note || undefined, expectedAmountMinor: preview.amountMinor, confirmed: form.confirmed,
        }), recovery ? 'Recovery recorded.' : 'Settlement recorded.', onDone)
      }}>
      <p>
        {recovery ? <>Recover <strong>{amount}</strong> from {preview.partyName}</> : <>Pay <strong>{amount}</strong> to {preview.partyName}</>}
        {' '}covering {preview.items.length} record(s).
        {preview.heldCount > 0 && <span className="text-charcoal-500"> {preview.heldCount} record(s) are still held and not included.</span>}
      </p>
      {preview.blockedReason && <p role="alert" className="text-burgundy-700">{preview.blockedReason}</p>}
      {!recovery && preview.minimumMinor > preview.amountMinor && (
        <p className="text-charcoal-600">Below the minimum payment of {preview.currency} {minorToInput(preview.minimumMinor, preview.currency)}.</p>
      )}
      <div className="grid gap-2 sm:grid-cols-3">
        <input aria-label="External payment reference" className={field} required placeholder="Bank / M-Pesa / Paystack reference" value={form.externalReference} onChange={(e) => setForm({ ...form, externalReference: e.target.value })} />
        <input aria-label="Date paid" className={field} type="date" required max={isoDay()} value={form.paidOn} onChange={(e) => setForm({ ...form, paidOn: e.target.value })} />
        <input aria-label="Payment method" className={field} placeholder="Method (optional)" value={form.paymentMethod} onChange={(e) => setForm({ ...form, paymentMethod: e.target.value })} />
        <input aria-label="Note" className={`${field} sm:col-span-3`} placeholder="Note (optional)" value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} />
      </div>
      <label className="inline-flex items-center gap-1 text-xs">
        <input type="checkbox" checked={form.confirmed} onChange={(e) => setForm({ ...form, confirmed: e.target.checked })} />
        I confirm {amount} was {recovery ? 'received' : 'paid'} outside WSF
      </label>
      <div><button type="submit" className="btn-primary !py-1 text-sm" disabled={!form.confirmed}>{recovery ? 'Record recovery' : 'Record settlement'}</button></div>
      <p className="text-xs text-charcoal-500">Never enter bank account numbers here. A reference can only be used once.</p>
    </form>
  )
}

function SettlementsTab({ canManage }) {
  const [due, setDue] = useState(null)
  const [history, setHistory] = useState(null)
  const [open, setOpen] = useState('')
  const load = useCallback(() => {
    fetchSettlementsDue().then(setDue).catch(() => setDue(false))
    fetchSettlements().then((d) => setHistory(listOf(d))).catch(() => setHistory(false))
  }, [])
  useEffect(() => { load() }, [load])
  const keyOf = (r) => `${r.partyType}:${r.partyId}:${r.currency}`
  return (
    <div className="space-y-6">
      <p className="max-w-3xl text-xs text-charcoal-600">Partners and affiliates are paid outside WSF (bank, M-Pesa or Paystack) and the payment is recorded here afterwards with its reference. What is owed is worked out from verified sales and refunds; each currency is separate. Sales settled by a Paystack split are never listed here.</p>
      <section aria-label="Due">
        <h2 className="mb-2 font-serif text-xl text-charcoal">Due</h2>
        {due === null && <p className="text-sm text-charcoal-600">Loading…</p>}
        {due === false && <p className="text-sm text-burgundy-700">Couldn&apos;t load what is due.</p>}
        {Array.isArray(due) && due.length === 0 && <p className="text-sm text-charcoal-600">Nothing is owed or due for recovery.</p>}
        {Array.isArray(due) && due.length > 0 && (
          <ul className="space-y-2">
            {due.map((r) => (
              <li key={keyOf(r)} className="border border-taupe-200 p-3 text-sm">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span><strong>{r.partyName}</strong> <span className="text-xs text-charcoal-500">({r.partyType})</span> · {r.currency}</span>
                  {canManage && (r.payableNowMinor > 0 || r.recoveryDueMinor > 0) && (
                    <button type="button" className="btn-secondary !py-1 text-sm" onClick={() => setOpen(open === keyOf(r) ? '' : keyOf(r))}>
                      {r.netDueMinor < 0 ? 'Record recovery' : 'Record settlement'}
                    </button>
                  )}
                </div>
                <p className="text-xs text-charcoal-600">
                  Unsettled {r.outstandingFormatted} · payable now {r.payableNowFormatted} · held {r.heldFormatted}
                  {r.recoveryDueMinor > 0 && ` · to recover ${r.recoveryDueFormatted}`}
                </p>
                {open === keyOf(r) && <SettlementForm due={r} onDone={() => { setOpen(''); load() }} />}
              </li>
            ))}
          </ul>
        )}
      </section>
      <section aria-label="Settlement history">
        <h2 className="mb-2 font-serif text-xl text-charcoal">Recorded</h2>
        {history === null && <p className="text-sm text-charcoal-600">Loading…</p>}
        {history === false && <p className="text-sm text-burgundy-700">Couldn&apos;t load settlements.</p>}
        {Array.isArray(history) && history.length === 0 && <p className="text-sm text-charcoal-600">No settlements recorded yet.</p>}
        {Array.isArray(history) && history.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-taupe-100 text-xs uppercase text-charcoal-600">
                <tr><th className="px-2 py-2">Paid on</th><th className="px-2 py-2">Party</th><th className="px-2 py-2">Kind</th><th className="px-2 py-2">Amount</th><th className="px-2 py-2">Reference</th><th className="px-2 py-2">Recorded by</th></tr>
              </thead>
              <tbody>
                {history.map((h) => (
                  <tr key={h.id} className="border-t border-taupe-200 align-top">
                    <td className="px-2 py-2 text-xs">{h.paidOn}</td>
                    <td className="px-2 py-2">{h.partyName}<span className="block text-xs text-charcoal-500">{h.partyType} · {h.recordCount} record(s)</span></td>
                    <td className="px-2 py-2">{h.kind}</td>
                    <td className="px-2 py-2">{h.amount.formatted}</td>
                    <td className="px-2 py-2 font-mono text-xs">{h.externalReference}{h.paymentMethod && <span className="block font-sans text-charcoal-500">{h.paymentMethod}</span>}{h.note && <span className="block font-sans text-charcoal-500">{h.note}</span>}</td>
                    <td className="px-2 py-2 text-xs">{h.recordedBy || '—'}<span className="block text-charcoal-500">{h.recordedAt?.slice(0, 16).replace('T', ' ')}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  )
}

function ReportTab() {
  const [range, setRange] = useState({ from: monthStart(), to: isoDay() })
  const [report, setReport] = useState(null)
  const [error, setError] = useState('')
  const load = useCallback(() => {
    fetchCommerceReport(range).then((r) => { setError(''); setReport(r) }).catch((err) => { setReport(null); setError(errorMessage(err, "Couldn't load the report.")) })
  }, [range])
  useEffect(() => { load() }, [load])
  return (
    <div className="space-y-4">
      <p className="max-w-3xl text-sm text-charcoal-600">Provider-verified payments only. Each currency is reported on its own; KES and USD are never added together. Partner earnings and affiliate commissions are money owed to others, not WSF income. Unpaid, pending and failed orders are not counted.</p>
      <form className="flex flex-wrap items-end gap-2" onSubmit={(e) => { e.preventDefault(); load() }}>
        <label className="text-sm">From <input type="date" className={field} value={range.from} onChange={(e) => setRange({ ...range, from: e.target.value })} /></label>
        <label className="text-sm">To <input type="date" className={field} value={range.to} onChange={(e) => setRange({ ...range, to: e.target.value })} /></label>
      </form>
      {error && <p role="alert" className="text-sm text-burgundy-700">{error}</p>}
      {!report && !error && <p className="text-sm text-charcoal-600">Loading…</p>}
      {report && (
        <div className="grid gap-4 lg:grid-cols-2">
          {report.currencies.map((b) => (
            <section key={b.currency} aria-label={`${b.currency} figures`} className="border border-taupe-200 p-4">
              <h2 className="font-serif text-xl text-charcoal">{b.currency}</h2>
              <p className="text-xs text-charcoal-500">{b.verifiedPayments} verified payment{b.verifiedPayments === 1 ? '' : 's'}</p>
              <table className="mt-2 w-full text-left text-sm">
                <caption className="sr-only">{b.currency} sales and obligations</caption>
                <tbody>
                  {REPORT_ROWS.map(([key, label, owed]) => (
                    <tr key={key} className="border-t border-taupe-100">
                      <th scope="row" className="py-1 font-normal">{label}{owed && <span className="ml-1 text-xs text-charcoal-500">(liability)</span>}</th>
                      <td className="py-1 text-right tabular-nums">{cell(b, key)}</td>
                    </tr>
                  ))}
                  {Object.entries(b.byKind || {}).map(([kind, row]) => (
                    <tr key={kind} className="border-t border-taupe-100 text-charcoal-600">
                      <th scope="row" className="py-1 pl-3 font-normal">{KIND_LABELS[kind] || kind} ({row.count})</th>
                      <td className="py-1 text-right tabular-nums">{cell(row, 'grossMinor')}</td>
                    </tr>
                  ))}
                  {SETTLEMENT_ROWS.map(([key, label, owed]) => (
                    <tr key={key} className="border-t border-taupe-100">
                      <th scope="row" className="py-1 font-normal">{label}{owed && <span className="ml-1 text-xs text-charcoal-500">(liability)</span>}</th>
                      <td className="py-1 text-right tabular-nums">{cell(b, key)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {b.unreconciledFeeSales > 0 && <p className="mt-2 text-xs text-charcoal-600">{b.unreconciledFeeSales} partner sale(s) have no reconciled provider fee yet, so WSF&apos;s figure is before those fees.</p>}
            </section>
          ))}
        </div>
      )}
      {report?.definitions && (
        <details className="text-sm text-charcoal-600">
          <summary className="cursor-pointer">How each figure is calculated</summary>
          <dl className="mt-2 space-y-1">
            {Object.entries(report.definitions).map(([k, v]) => (<div key={k}><dt className="font-medium">{k.replace(/Minor$/, '')}</dt><dd>{v}</dd></div>))}
          </dl>
        </details>
      )}
    </div>
  )
}

function ReconciliationTab() {
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  async function run() {
    setBusy(true); setError('')
    try { setResult(await fetchReconciliation()) } catch (err) { setError(errorMessage(err, "Couldn't run the check.")) }
    setBusy(false)
  }
  return (
    <div className="space-y-3">
      <p className="max-w-3xl text-sm text-charcoal-600">A read-only check of verified payments, access, discounts, partner sales and settlements. It changes nothing. Any correction is made through the existing audited actions (a sale record or a settlement), never from here.</p>
      <button type="button" className="border border-burgundy-700 px-3 py-2 text-sm text-burgundy-700" disabled={busy} onClick={run}>{busy ? 'Checking…' : 'Run check'}</button>
      {error && <p role="alert" className="text-sm text-burgundy-700">{error}</p>}
      {result && (
        <div aria-live="polite" className="space-y-2">
          <p className="text-sm">Checked {result.checkedPayments} verified payment(s). {result.issues.length === 0 ? 'No discrepancies found.' : `${result.issues.length} discrepanc${result.issues.length === 1 ? 'y' : 'ies'} found.`}</p>
          {result.issues.length > 0 && (
            <table className="w-full text-left text-sm">
              <caption className="sr-only">Discrepancies</caption>
              <thead><tr><th scope="col">Check</th><th scope="col">Severity</th><th scope="col">Detail</th></tr></thead>
              <tbody>
                {result.issues.map((issue, i) => (
                  <tr key={i} className="border-t border-taupe-100 align-top">
                    <td className="py-1 pr-2">{checkLabel(issue.check)}</td>
                    <td className="py-1 pr-2">{issue.severity}</td>
                    <td className="py-1">{issue.message}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
    </div>
  )
}

export default function AdminFinance() {
  const user = useSelector((s) => s.auth.user)
  const [tab, setTab] = useState('report')
  const [partners, setPartners] = useState([])
  useEffect(() => { fetchPartners().then((d) => setPartners(listOf(d))).catch(() => setPartners([])) }, [])
  const canManage = hasPermission(user, 'finance.manage')
  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-serif text-3xl text-charcoal">Finance</h1>
        <p className="mt-1 max-w-2xl text-sm text-charcoal-600">Verified sales, refunds, partner and affiliate allocations, and manual settlements. KES and USD are always kept separate. Payment status comes from Paystack: <a className="text-burgundy-700 underline" href={PAYSTACK_DASHBOARD} target="_blank" rel="noopener noreferrer">open the Paystack Dashboard</a>. Commerce switches are in <Link className="text-burgundy-700 underline" to="/admin/settings">Settings &gt; Payments</Link>.</p>
      </div>
      <div role="tablist" className="flex flex-wrap gap-1 border-b border-taupe-200">
        {TABS.map(([k, label]) => (
          <button key={k} role="tab" type="button" aria-selected={tab === k}
            className={`px-3 py-2 text-sm ${tab === k ? 'border-b-2 border-burgundy-700 text-charcoal' : 'text-charcoal-600'}`}
            onClick={() => setTab(k)}>{label}</button>
        ))}
      </div>
      {tab === 'report' && <ReportTab />}
      {tab === 'reconciliation' && <ReconciliationTab />}
      {tab === 'sales' && <SalesTab partners={partners} canManage={canManage} />}
      {tab === 'settlements' && <SettlementsTab canManage={canManage} />}
    </div>
  )
}
