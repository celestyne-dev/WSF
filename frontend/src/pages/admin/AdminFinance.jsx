import { useCallback, useEffect, useState } from 'react'
import { useSelector } from 'react-redux'
import { toast } from 'react-toastify'
import {
  createAdjustment, downloadStatementCsv, errorMessage, fetchActivation, fetchLedger, fetchPartners, fetchPayouts,
  fetchCommerceReport, fetchReconciliation, fetchSales, finalizeStatement, payoutAction, previewStatement, proposePayout, reverseEntry, saleAction, saveActivation,
} from '../../api/adminPartners'
import { hasPermission } from '../../utils/permissions'
import { minorToInput, previousPeriod, toMinor } from '../../utils/commerceInput'
import { fetchAffiliates } from '../../api/affiliates'
import { cell, checkLabel, isoDay, KIND_LABELS, monthStart, PAYOUT_ROWS, REPORT_ROWS } from '../../utils/commerceReport'

// Studio > Revenue > Finance: partner sales, the append-only ledger, manual
// payouts, monthly statements and the commerce activation switches. WSF
// never moves money from here: a payout is recorded after it was paid
// outside the platform. Amounts arrive server-formatted; inputs are parsed
// from strings into integer minor units (utils/commerceInput.js).
const field = 'border border-taupe-300 bg-white px-3 py-2 text-sm'
const TABS = [['report', 'Report'], ['reconciliation', 'Reconciliation'], ['sales', 'Sales'], ['ledger', 'Ledger'], ['payouts', 'Payouts'], ['statements', 'Statements'], ['activation', 'Activation']]
const listOf = (data) => (Array.isArray(data) ? data : data?.items || [])
// Batch D6a: the ledger, payout and statement tabs serve partners AND
// affiliates. A party is chosen by key "partner:ID" or "affiliate:ID".
const partyOf = (key) => {
  const [partyType, id] = String(key || '').split(':')
  return { partyType: partyType || 'partner', partyId: id ? Number(id) : '' }
}
function PartyOptions({ partners, affiliates = [], payoutOnly = false }) {
  const ps = payoutOnly ? partners.filter((p) => p.payoutEligible) : partners
  const as = payoutOnly ? affiliates.filter((a) => a.payoutEligible) : affiliates
  return (
    <>
      {ps.length > 0 && <optgroup label="Learning partners">{ps.map((p) => <option key={`p${p.id}`} value={`partner:${p.id}`}>{p.organization.name}</option>)}</optgroup>}
      {as.length > 0 && <optgroup label="Affiliates">{as.map((a) => <option key={`a${a.id}`} value={`affiliate:${a.id}`}>{a.displayName}</option>)}</optgroup>}
    </>
  )
}
const newKey = () => (globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random().toString(36).slice(2)}`)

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

function Filters({ partners, affiliates, value, onChange, extra }) {
  return (
    <div className="flex flex-wrap items-end gap-2">
      <label className="text-sm">
        <span className="mb-1 block text-xs text-charcoal-600">{affiliates ? 'Party' : 'Partner'}</span>
        <select className={field} value={value.partnerId} onChange={(e) => onChange({ ...value, partnerId: e.target.value })}>
          <option value="">{affiliates ? 'All partners (choose an affiliate to see theirs)' : 'All partners'}</option>
          {affiliates ? <PartyOptions partners={partners} affiliates={affiliates} />
            : partners.map((p) => <option key={p.id} value={p.id}>{p.organization.name}</option>)}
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
              <tr><th className="px-2 py-2">Reference</th><th className="px-2 py-2">Partner / program</th><th className="px-2 py-2">Charged</th><th className="px-2 py-2">Partner earnings</th><th className="px-2 py-2">Fee / tax</th><th className="px-2 py-2">Dispute</th>{canManage && <th className="px-2 py-2">Record</th>}</tr>
            </thead>
            <tbody>
              {rows.map((s) => (
                <tr key={s.id} className="border-t border-taupe-200 align-top">
                  <td className="px-2 py-2 font-mono text-xs">{s.paymentReference}<br /><span className="font-sans text-charcoal-500">{s.agreementReference} v{s.agreementVersion}</span></td>
                  <td className="px-2 py-2">{s.partnerName}<br /><span className="text-charcoal-500">{s.program.title}</span></td>
                  <td className="px-2 py-2">{s.charged.formatted}{s.discount.minor > 0 && <span className="block text-xs text-charcoal-500">after {s.discount.formatted} discount</span>}</td>
                  <td className="px-2 py-2">{s.partnerEarnings.formatted}</td>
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
      <p className="text-xs text-charcoal-500">Recording a refund or chargeback adjusts the ledger only. Refunds are executed in Paystack by an authorised person, never from here.</p>
    </div>
  )
}

function LedgerTab({ partners, affiliates, canManage }) {
  const [filters, setFilters] = useState({ partnerId: '', currency: '' })
  const [rows, setRows] = useState(null)
  const [adj, setAdj] = useState({ partnerId: '', currency: 'KES', amount: '', direction: 'credit', reason: '', key: newKey() })
  const load = useCallback(() => fetchLedger({ ...partyOf(filters.partnerId), currency: filters.currency })
    .then((d) => setRows(listOf(d))).catch(() => setRows(false)), [filters])
  useEffect(() => { load() }, [load])

  async function submitAdjustment(e) {
    e.preventDefault()
    const minor = toMinor(adj.amount, adj.currency)
    if (!minor) return toast.error(`Enter a ${adj.currency} amount above zero with at most 2 decimals.`)
    const amountMinor = adj.direction === 'debit' ? -minor : minor
    if (!window.confirm(`Post a manual ${adj.direction} of ${adj.currency} ${adj.amount}? Ledger entries can't be edited, only reversed.`)) return
    const ok = await attempt(() => createAdjustment({
      ...partyOf(adj.partnerId), currency: adj.currency, amountMinor,
      reason: adj.reason, idempotencyKey: adj.key,
    }), 'Adjustment posted.', load)
    if (ok) setAdj({ ...adj, amount: '', reason: '', key: newKey() })
  }
  return (
    <div className="space-y-4">
      <Filters partners={partners} affiliates={affiliates} value={filters} onChange={setFilters} />
      {rows === null && <p className="text-sm text-charcoal-600">Loading…</p>}
      {rows === false && <p className="text-sm text-burgundy-700">Couldn&apos;t load the ledger.</p>}
      {Array.isArray(rows) && rows.length === 0 && <p className="text-sm text-charcoal-600">No ledger entries.</p>}
      {Array.isArray(rows) && rows.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-taupe-100 text-xs uppercase text-charcoal-600">
              <tr><th className="px-2 py-2">When</th><th className="px-2 py-2">Type</th><th className="px-2 py-2">Amount</th><th className="px-2 py-2">Reserved</th><th className="px-2 py-2">Reference / memo</th><th className="px-2 py-2">By</th>{canManage && <th className="px-2 py-2" />}</tr>
            </thead>
            <tbody>
              {rows.map((e) => (
                <tr key={e.id} className="border-t border-taupe-200">
                  <td className="px-2 py-2 text-xs">{e.effectiveAt?.slice(0, 16).replace('T', ' ')}</td>
                  <td className="px-2 py-2">{e.entryType.replace(/_/g, ' ')}</td>
                  <td className="px-2 py-2">{e.amount.minor !== 0 ? e.amount.formatted : '—'}</td>
                  <td className="px-2 py-2">{e.reserved.minor !== 0 ? e.reserved.formatted : '—'}</td>
                  <td className="px-2 py-2 text-xs">{e.sourceReference}{e.memo && <span className="block text-charcoal-500">{e.memo}</span>}</td>
                  <td className="px-2 py-2 text-xs">{e.createdBy || e.source}</td>
                  {canManage && (
                    <td className="px-2 py-2">
                      {e.entryType === 'manual_adjustment' && (
                        <button type="button" className="text-xs text-burgundy-700 underline" onClick={() => {
                          const reason = window.prompt('Why is this adjustment being reversed?')
                          if (reason) attempt(() => reverseEntry(e.id, reason), 'Reversal posted.', load)
                        }}>Reverse</button>
                      )}
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {canManage && (
        <form onSubmit={submitAdjustment} className="grid gap-2 border border-taupe-200 p-3 sm:grid-cols-6" aria-label="Manual adjustment">
          <p className="text-sm font-semibold sm:col-span-6">Manual adjustment</p>
          <select aria-label="Party" className={`${field} sm:col-span-2`} required value={adj.partnerId} onChange={(e) => setAdj({ ...adj, partnerId: e.target.value })}>
            <option value="">Partner or affiliate…</option>
            <PartyOptions partners={partners} affiliates={affiliates} />
          </select>
          <select aria-label="Currency" className={field} value={adj.currency} onChange={(e) => setAdj({ ...adj, currency: e.target.value })}>
            <option>KES</option><option>USD</option>
          </select>
          <select aria-label="Direction" className={field} value={adj.direction} onChange={(e) => setAdj({ ...adj, direction: e.target.value })}>
            <option value="credit">Credit</option><option value="debit">Debit</option>
          </select>
          <input aria-label="Amount" className={field} inputMode="decimal" placeholder="Amount" value={adj.amount} onChange={(e) => setAdj({ ...adj, amount: e.target.value })} />
          <input aria-label="Reason" className={field} required placeholder="Reason" value={adj.reason} onChange={(e) => setAdj({ ...adj, reason: e.target.value })} />
          <button type="submit" className="btn-secondary !py-2 text-sm sm:col-span-6 sm:justify-self-start">Post adjustment</button>
        </form>
      )}
    </div>
  )
}

function CompleteForm({ payout, onDone }) {
  const [form, setForm] = useState({ externalReference: '', paidOn: '', paymentMethod: '', confirmed: false })
  return (
    <form className="mt-2 grid gap-2 border border-taupe-200 p-2 sm:grid-cols-4" aria-label="Record payment"
      onSubmit={(e) => { e.preventDefault(); attempt(() => payoutAction(payout.id, 'complete', form), 'Payout recorded as paid.', onDone) }}>
      <input aria-label="External payment reference" className={field} required placeholder="Bank / M-Pesa reference" value={form.externalReference} onChange={(e) => setForm({ ...form, externalReference: e.target.value })} />
      <input aria-label="Date paid" className={field} type="date" required value={form.paidOn} onChange={(e) => setForm({ ...form, paidOn: e.target.value })} />
      <input aria-label="Payment method" className={field} placeholder="Method (optional)" value={form.paymentMethod} onChange={(e) => setForm({ ...form, paymentMethod: e.target.value })} />
      <label className="inline-flex items-center gap-1 text-xs">
        <input type="checkbox" checked={form.confirmed} onChange={(e) => setForm({ ...form, confirmed: e.target.checked })} />
        I confirm this {payout.amount.formatted} was paid outside WSF
      </label>
      <button type="submit" className="btn-primary !py-1 text-sm sm:col-span-4 sm:justify-self-start" disabled={!form.confirmed}>Record payment</button>
    </form>
  )
}

function PayoutsTab({ partners, affiliates, canManage, canApprove }) {
  const [filters, setFilters] = useState({ partnerId: '', currency: '' })
  const [rows, setRows] = useState(null)
  const [completing, setCompleting] = useState(null)
  const [proposal, setProposal] = useState({ partnerId: '', currency: 'KES', amount: '', periodLabel: previousPeriod(), note: '' })
  const load = useCallback(() => fetchPayouts({ ...partyOf(filters.partnerId), currency: filters.currency })
    .then((d) => setRows(listOf(d))).catch(() => setRows(false)), [filters])
  useEffect(() => { load() }, [load])

  async function propose(e) {
    e.preventDefault()
    let amountMinor
    if (proposal.amount.trim()) {
      amountMinor = toMinor(proposal.amount, proposal.currency)
      if (!amountMinor) return toast.error('Enter an amount above zero with at most 2 decimals, or leave it blank to propose the full eligible balance.')
    }
    const ok = await attempt(() => proposePayout({
      ...partyOf(proposal.partnerId), currency: proposal.currency, amountMinor,
      periodLabel: proposal.periodLabel, note: proposal.note,
    }), 'Payout proposed for approval.', load)
    if (ok) setProposal({ ...proposal, amount: '', note: '' })
  }
  const close = (p, action) => {
    const reason = window.prompt(`Reason to ${action} this payout:`)
    if (reason) attempt(() => payoutAction(p.id, action, { reason }), 'Payout updated.', load)
  }
  return (
    <div className="space-y-4">
      <p className="text-xs text-charcoal-600">Payouts are made outside WSF (bank or M-Pesa) and recorded here afterwards. Approval reserves the amount so it can&apos;t be paid twice.</p>
      <Filters partners={partners} affiliates={affiliates} value={filters} onChange={setFilters} />
      {rows === null && <p className="text-sm text-charcoal-600">Loading…</p>}
      {rows === false && <p className="text-sm text-burgundy-700">Couldn&apos;t load payouts.</p>}
      {Array.isArray(rows) && rows.length === 0 && <p className="text-sm text-charcoal-600">No payouts yet.</p>}
      <ul className="space-y-2">
        {Array.isArray(rows) && rows.map((p) => (
          <li key={p.id} className="border border-taupe-200 p-3 text-sm">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span><strong>{p.amount.formatted}</strong> · {p.partyName} {p.periodLabel && `· ${p.periodLabel}`}</span>
              <span className="text-xs uppercase tracking-wide text-charcoal-600">{p.status}{p.reconciledAt ? ' · reconciled' : ''}</span>
            </div>
            <p className="text-xs text-charcoal-500">
              Proposed by {p.proposedBy}{p.approvedBy && ` · approved by ${p.approvedBy}`}
              {p.externalReference && ` · paid ${p.paidOn}, ref ${p.externalReference}`}{p.closedReason && ` · ${p.closedReason}`}
            </p>
            <div className="mt-2 flex flex-wrap gap-2">
              {p.status === 'proposed' && canApprove && <button type="button" className="btn-secondary !py-1 text-sm" onClick={() => window.confirm(`Approve and reserve ${p.amount.formatted}?`) && attempt(() => payoutAction(p.id, 'approve'), 'Approved and reserved.', load)}>Approve</button>}
              {p.status === 'proposed' && canManage && <button type="button" className="btn-secondary !py-1 text-sm" onClick={() => close(p, 'reject')}>Reject</button>}
              {p.status === 'approved' && canManage && <button type="button" className="btn-secondary !py-1 text-sm" onClick={() => setCompleting(completing === p.id ? null : p.id)}>Record payment</button>}
              {p.status === 'approved' && canManage && <button type="button" className="btn-secondary !py-1 text-sm" onClick={() => close(p, 'cancel')}>Cancel</button>}
              {p.status === 'approved' && canManage && <button type="button" className="btn-secondary !py-1 text-sm" onClick={() => close(p, 'fail')}>Mark failed</button>}
              {p.status === 'completed' && !p.reconciledAt && canManage && <button type="button" className="btn-secondary !py-1 text-sm" onClick={() => {
                const note = window.prompt('How was this matched (e.g. bank statement line)?')
                if (note) attempt(() => payoutAction(p.id, 'reconcile', { note }), 'Reconciled.', load)
              }}>Reconcile</button>}
            </div>
            {completing === p.id && <CompleteForm payout={p} onDone={() => { setCompleting(null); load() }} />}
          </li>
        ))}
      </ul>
      {canManage && (
        <form onSubmit={propose} className="grid gap-2 border border-taupe-200 p-3 sm:grid-cols-5" aria-label="Propose payout">
          <p className="text-sm font-semibold sm:col-span-5">Propose a payout</p>
          <select aria-label="Party" className={`${field} sm:col-span-2`} required value={proposal.partnerId} onChange={(e) => setProposal({ ...proposal, partnerId: e.target.value })}>
            <option value="">Partner or affiliate…</option>
            <PartyOptions partners={partners} affiliates={affiliates} payoutOnly />
          </select>
          <select aria-label="Currency" className={field} value={proposal.currency} onChange={(e) => setProposal({ ...proposal, currency: e.target.value })}><option>KES</option><option>USD</option></select>
          <input aria-label="Amount" className={field} inputMode="decimal" placeholder="Amount (blank = all eligible)" value={proposal.amount} onChange={(e) => setProposal({ ...proposal, amount: e.target.value })} />
          <input aria-label="Period" className={field} placeholder="Period" value={proposal.periodLabel} onChange={(e) => setProposal({ ...proposal, periodLabel: e.target.value })} />
          <input aria-label="Note" className={`${field} sm:col-span-4`} placeholder="Note (optional)" value={proposal.note} onChange={(e) => setProposal({ ...proposal, note: e.target.value })} />
          <button type="submit" className="btn-secondary !py-2 text-sm">Propose</button>
          <p className="text-xs text-charcoal-500 sm:col-span-5">Only partners and affiliates marked payout-eligible are listed. Never enter bank account numbers here.</p>
        </form>
      )}
    </div>
  )
}

function StatementsTab({ partners, affiliates, canApprove }) {
  const [params, setParams] = useState({ partnerId: '', currency: 'KES', period: previousPeriod() })
  const [statement, setStatement] = useState(null)
  const query = { ...partyOf(params.partnerId), currency: params.currency, period: params.period }
  const preview = () => attempt(async () => setStatement(await previewStatement(query)))
  const s = statement?.statement
  const fmt = (minor) => `${s.currency} ${minorToInput(minor, s.currency)}`
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-2">
        <select aria-label="Party" className={field} value={params.partnerId} onChange={(e) => setParams({ ...params, partnerId: e.target.value })}>
          <option value="">Partner or affiliate…</option>
          <PartyOptions partners={partners} affiliates={affiliates} />
        </select>
        <select aria-label="Currency" className={field} value={params.currency} onChange={(e) => setParams({ ...params, currency: e.target.value })}><option>KES</option><option>USD</option></select>
        <input aria-label="Month" className={field} type="month" value={params.period} onChange={(e) => setParams({ ...params, period: e.target.value })} />
        <button type="button" className="btn-secondary !py-2 text-sm" disabled={!params.partnerId} onClick={preview}>Preview</button>
        <button type="button" className="btn-secondary !py-2 text-sm" disabled={!params.partnerId} onClick={() => attempt(() => downloadStatementCsv(query))}>Download CSV</button>
        {canApprove && (
          <button type="button" className="btn-primary !py-2 text-sm" disabled={!params.partnerId} onClick={() => window.confirm('Finalize this statement? A finalized statement is stored and cannot be changed.')
            && attempt(async () => setStatement(await finalizeStatement(query)), 'Statement finalized.')}>
            Finalize
          </button>
        )}
      </div>
      {s && (
        <div className="border border-taupe-200 p-3 text-sm">
          <p className="mb-2 text-xs text-charcoal-600">{s.period} · {s.currency} · timezone {s.timezone}{statement.finalized || statement.created !== undefined ? ' · finalized' : ' · preview (not stored)'}</p>
          <dl className="grid gap-1 sm:grid-cols-2">
            {[['Opening balance', 'openingBalanceMinor'], ['Revenue allocation', 'revenueAllocationMinor'], ['Deductions', 'deductionsMinor'],
              ['Refund and chargeback adjustments', 'refundAdjustmentsMinor'], ['Manual adjustments', 'manualAdjustmentsMinor'],
              ['Payouts', 'payoutsMinor'], ['Closing balance', 'closingBalanceMinor'], ['Outstanding payable', 'outstandingPayableMinor']].map(([label, key]) => (
              <div key={key} className="flex justify-between"><dt className="text-charcoal-600">{label}</dt><dd>{fmt(s[key])}</dd></div>
            ))}
          </dl>
          <p className="mt-2 text-xs text-charcoal-500">{s.verifiedSales.count} verified sale(s) and {s.lines.length} ledger line(s) in the period. No customer personal data is included.</p>
        </div>
      )}
    </div>
  )
}

function ActivationTab({ canManage }) {
  const [flags, setFlags] = useState(null)
  const load = () => fetchActivation().then(setFlags).catch(() => setFlags(false))
  useEffect(() => { load() }, [])
  if (flags === null) return <p className="text-sm text-charcoal-600">Loading…</p>
  if (flags === false) return <p className="text-sm text-burgundy-700">Couldn&apos;t load activation switches.</p>
  return (
    <div className="space-y-3">
      <p className="text-sm text-charcoal-600">Every commercial feature is off until its prerequisites (contract, payment-provider authorisation, tax advice) are confirmed by the owner. Every change is audited.</p>
      <ul className="divide-y divide-taupe-200 border border-taupe-200">
        {flags.map((f) => (
          <li key={f.key} className="flex items-center justify-between gap-2 px-3 py-2 text-sm">
            <span>{f.label}{f.blockedReason && <span className="block text-xs text-charcoal-500">{f.blockedReason}</span>}</span>
            <label className="inline-flex items-center gap-2">
              <input type="checkbox" aria-label={f.label} checked={f.enabled} disabled={!canManage || Boolean(f.blockedReason)}
                onChange={(e) => {
                  const next = e.target.checked
                  if (next && !window.confirm(`Switch on "${f.label}"? Only do this once its prerequisites are approved.`)) return
                  attempt(() => saveActivation({ [f.key]: next }), 'Saved.', load)
                }} />
              {f.enabled ? 'On' : 'Off'}
            </label>
          </li>
        ))}
      </ul>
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
                  {PAYOUT_ROWS.map(([key, label, owed]) => (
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
      <p className="max-w-3xl text-sm text-charcoal-600">A read-only check of verified payments, access, discounts, the ledger and payouts. It changes nothing. Any correction is made through the existing audited actions (a sale review, a ledger adjustment or a payout action), never from here.</p>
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
  const [affiliates, setAffiliates] = useState([])
  useEffect(() => { fetchPartners().then((d) => setPartners(listOf(d))).catch(() => setPartners([])) }, [])
  useEffect(() => { fetchAffiliates().then((d) => setAffiliates(listOf(d))).catch(() => setAffiliates([])) }, [])
  const canManage = hasPermission(user, 'finance.manage')
  const canApprove = hasPermission(user, 'finance.approve')
  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-serif text-3xl text-charcoal">Finance</h1>
        <p className="mt-1 max-w-2xl text-sm text-charcoal-600">Partner revenue, the append-only ledger, manual payouts and monthly statements. KES and USD are always kept separate.</p>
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
      {tab === 'ledger' && <LedgerTab partners={partners} affiliates={affiliates} canManage={canManage} />}
      {tab === 'payouts' && <PayoutsTab partners={partners} affiliates={affiliates} canManage={canManage} canApprove={canApprove} />}
      {tab === 'statements' && <StatementsTab partners={partners} affiliates={affiliates} canApprove={canApprove} />}
      {tab === 'activation' && <ActivationTab canManage={canManage} />}
    </div>
  )
}
