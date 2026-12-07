import { Fragment, useEffect, useState } from 'react'
import { toast } from 'react-toastify'
import {
  fetchDigitalOrder, fetchDigitalOrders, recordPartialRefund, resendDigitalOrderAccess, reverifyDigitalOrder, revokeDigitalOrder,
} from '../../api/adminCommerce'
import Pagination from '../../components/ui/Pagination'
import { amountStringToMinor } from '../../utils/bundleForm'

// Studio > Shop > Digital orders: premium Resource checkouts (guest and
// account). Payments only become paid through Paystack verification; the
// "Re-check with Paystack" action asks Paystack, it never sets a status.
const FILTERS = [
  ['kind', 'Product', [['', 'All'], ['download', 'Downloads'], ['course', 'Courses'], ['bundle', 'Course bundles']]],
  ['activation', 'Course activation', [['', 'All'], ['pending', 'Awaiting activation']]],
  ['mode', 'Customer', [['', 'All'], ['guest', 'Guest'], ['account', 'Registered']]],
  ['paymentStatus', 'Payment', [['', 'All'], ['pending', 'Pending'], ['consumed', 'Successful'], ['verified', 'Verified (needs review)'], ['failed', 'Failed'], ['abandoned', 'Abandoned']]],
  ['purchaseStatus', 'Purchase', [['', 'All'], ['active', 'Active'], ['refunded', 'Refunded'], ['revoked', 'Revoked']]],
  ['fulfilled', 'Fulfilled', [['', 'All'], ['yes', 'Fulfilled'], ['no', 'Not fulfilled']]],
  ['claimed', 'Account link', [['', 'All'], ['no', 'Unclaimed guest'], ['yes', 'Claimed guest']]],
  ['emailStatus', 'Email', [['', 'All'], ['sent', 'Sent'], ['failed', 'Failed'], ['pending', 'Pending']]],
]
const field = 'border border-taupe-300 bg-white px-2 py-1.5 text-sm'

function Detail({ reference, onChanged }) {
  const [order, setOrder] = useState(null)
  const [busy, setBusy] = useState(null)
  const [reason, setReason] = useState('')
  const [partial, setPartial] = useState({ amount: '', reason: '', key: '' })
  useEffect(() => { fetchDigitalOrder(reference).then(setOrder).catch(() => setOrder(false)) }, [reference])
  if (order === null) return <p className="p-4 text-sm text-charcoal-600">Loading…</p>
  if (order === false) return <p className="p-4 text-sm text-burgundy-700">Couldn&apos;t load this order.</p>

  async function act(name, fn, success) {
    setBusy(name)
    try {
      await fn()
      toast.success(success)
      setOrder(await fetchDigitalOrder(reference))
      onChanged()
      return true
    } catch (err) {
      toast.error(err?.response?.data?.error?.message || 'That didn\'t work.')
      return false
    } finally {
      setBusy(null)
    }
  }
  const p = order.purchase
  return (
    <div className="space-y-4 bg-taupe-100/40 p-4 text-sm">
      <dl className="grid grid-cols-1 gap-2 sm:grid-cols-3">
        <div><dt className="text-xs text-charcoal-600">Customer</dt><dd>{order.customerName || '—'} · {order.customerEmail}</dd></div>
        <div><dt className="text-xs text-charcoal-600">Paystack reference</dt><dd className="font-mono text-xs">{order.reference}</dd></div>
        <div><dt className="text-xs text-charcoal-600">Verification</dt><dd>{order.verifiedAt ? `Verified ${new Date(order.verifiedAt).toLocaleString()}` : 'Not verified'}{order.reconciliationRequired && ` — mismatch: ${order.mismatches.join(', ')}`}</dd></div>
        <div><dt className="text-xs text-charcoal-600">Account</dt><dd>{p?.ownerUserId ? `Linked to user #${p.ownerUserId}${p.claimed ? ' (claimed)' : ''}` : order.checkoutMode === 'guest' ? 'Guest (no account)' : `User #${order.accountUserId ?? '—'}`}</dd></div>
        <div><dt className="text-xs text-charcoal-600">Confirmation email</dt><dd>{p?.emailStatus || '—'}</dd></div>
        <div><dt className="text-xs text-charcoal-600">Downloads issued</dt><dd>{order.downloadsIssued ?? 0}</dd></div>
        <div><dt className="text-xs text-charcoal-600">Terms accepted</dt><dd className="break-all">{order.termsVersion || 'Not recorded'}</dd></div>
        {p?.revokedAt && <div><dt className="text-xs text-charcoal-600">{p.status}</dt><dd>{new Date(p.revokedAt).toLocaleString()} — {p.revocationReason}</dd></div>}
      </dl>
      <div className="flex flex-wrap gap-2">
        {order.paymentStatus === 'pending' && (
          <button type="button" className="btn-secondary !py-1.5 text-xs" disabled={busy} onClick={() => act('verify', () => reverifyDigitalOrder(reference), 'Checked with Paystack.')}>Re-check with Paystack</button>
        )}
        {p?.status === 'active' && (
          <button type="button" className="btn-secondary !py-1.5 text-xs" disabled={busy} onClick={() => act('resend', () => resendDigitalOrderAccess(reference), 'Receipt sent.')}>{order.kind === 'course' && p.activationPending ? 'Resend activation link' : order.checkoutMode === 'guest' && !p.ownerUserId ? 'Resend access email' : 'Resend receipt'}</button>
        )}
      </div>
      {p?.status === 'active' && (
        <div className="border-t border-taupe-200 pt-3">
          <p className="text-xs text-charcoal-600"><strong>The money is refunded in the Paystack dashboard, not here.</strong> Recording it here ends this purchase&apos;s access (downloads and links stop; a course, or each course of a bundle, closes unless the learner has another entitlement such as Lifetime or another purchase; progress is kept). Files already downloaded can&apos;t be retrieved.</p>
          <div className="mt-2 flex flex-wrap gap-2">
            <input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Reason (required)" aria-label="Reason" className={`${field} min-w-[16rem] flex-1`} />
            <button type="button" className="btn-secondary !py-1.5 text-xs" disabled={busy || !reason.trim()} onClick={() => act('refund', () => revokeDigitalOrder(reference, 'refunded', reason), 'Refund recorded.')}>Record refund</button>
            <button type="button" className="btn-secondary !py-1.5 text-xs" disabled={busy || !reason.trim()} onClick={() => act('revoke', () => revokeDigitalOrder(reference, 'revoked', reason), 'Access revoked.')}>Revoke access</button>
          </div>
        </div>
      )}
      {order.bundlePrograms?.length > 0 && (
        <p className="text-xs text-charcoal-600"><strong>Bundle courses (as bought):</strong> {order.bundlePrograms.join(', ')}</p>
      )}
      {p?.partialRefunds?.length > 0 && (
        <ul className="text-xs text-charcoal-600">
          {p.partialRefunds.map((x, i) => <li key={i}>Partial refund {x.amountLabel} — {x.reason}{x.createdAt ? ` (${new Date(x.createdAt).toLocaleString()})` : ''}</li>)}
        </ul>
      )}
      {p?.status === 'active' && (
        <div className="border-t border-taupe-200 pt-3">
          <p className="text-xs text-charcoal-600"><strong>Partial refund (record only).</strong> Make the refund in Paystack first. Recording it keeps the purchase and all its access; the total must stay below the amount paid (use Record refund for a full refund).</p>
          <div className="mt-2 flex flex-wrap gap-2">
            <input value={partial.amount} onChange={(e) => setPartial({ ...partial, amount: e.target.value })} placeholder={`Amount (${order.currency})`} aria-label="Partial refund amount" inputMode="decimal" className={`${field} w-36`} />
            <input value={partial.reason} onChange={(e) => setPartial({ ...partial, reason: e.target.value })} placeholder="Reason (required)" aria-label="Partial refund reason" className={`${field} min-w-[12rem] flex-1`} />
            <button type="button" className="btn-secondary !py-1.5 text-xs"
              disabled={!!busy || !partial.reason.trim() || amountStringToMinor(partial.amount) == null}
              onClick={async () => {
                // One key per intended refund: a retry after an error reuses it, so it records once.
                const key = partial.key || `pr-${reference}-${Date.now()}`
                setPartial((x) => ({ ...x, key }))
                const ok = await act('partial', () => recordPartialRefund(reference, { amountMinor: amountStringToMinor(partial.amount), reason: partial.reason.trim(), idempotencyKey: key }), 'Partial refund recorded.')
                if (ok) setPartial({ amount: '', reason: '', key: '' })
              }}>Record partial refund</button>
          </div>
        </div>
      )}
      {order.history?.length > 0 && (
        <details>
          <summary className="cursor-pointer text-xs font-semibold text-charcoal-600">History ({order.history.length})</summary>
          <ul className="mt-2 space-y-1 text-xs text-charcoal-600">
            {order.history.map((h, i) => <li key={i}>{new Date(h.at).toLocaleString()} — {h.action}{h.byUserId ? ` (user #${h.byUserId})` : ''}</li>)}
          </ul>
        </details>
      )}
    </div>
  )
}

export default function AdminDigitalOrders() {
  const [filters, setFilters] = useState({ page: 1 })
  const [data, setData] = useState(null)
  const [open, setOpen] = useState(null)
  const [reload, setReload] = useState(0)

  useEffect(() => {
    let active = true
    fetchDigitalOrders(filters).then((d) => active && setData(d)).catch(() => active && setData({ items: [], pagination: null, error: true }))
    return () => { active = false }
  }, [filters, reload])

  const set = (key, value) => setFilters((f) => ({ ...f, [key]: value, page: 1 }))
  return (
    <div>
      <h1 className="font-serif text-2xl font-semibold text-charcoal">Digital orders</h1>
      <p className="mt-1 text-sm text-charcoal-600">eBooks, workbooks and other paid downloads — guest and registered purchases.</p>
      <div className="mt-5 flex flex-wrap items-end gap-3">
        <label className="flex flex-col text-xs text-charcoal-600">Search
          <input className={field} placeholder="Email, order, reference, product" onChange={(e) => set('q', e.target.value)} />
        </label>
        {FILTERS.map(([key, label, options]) => (
          <label key={key} className="flex flex-col text-xs text-charcoal-600">{label}
            <select className={field} value={filters[key] || ''} onChange={(e) => set(key, e.target.value)}>
              {options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          </label>
        ))}
        <label className="flex flex-col text-xs text-charcoal-600">Currency
          <input className={`${field} w-20 uppercase`} maxLength={3} onChange={(e) => set('currency', e.target.value)} />
        </label>
        <label className="flex flex-col text-xs text-charcoal-600">From<input type="date" className={field} onChange={(e) => set('from', e.target.value)} /></label>
        <label className="flex flex-col text-xs text-charcoal-600">To<input type="date" className={field} onChange={(e) => set('to', e.target.value)} /></label>
      </div>
      {!data ? <p className="mt-6 text-sm text-charcoal-600">Loading…</p> : data.items.length === 0 ? (
        <p className="mt-6 text-sm text-charcoal-600">{data.error ? 'Couldn\'t load orders.' : 'No orders match these filters.'}</p>
      ) : (
        <div className="mt-6 overflow-x-auto border border-taupe-200 bg-white">
          <table className="w-full min-w-[48rem] text-left text-sm">
            <thead className="border-b border-taupe-200 text-xs uppercase tracking-wide text-charcoal-600">
              <tr><th className="p-3">Date</th><th className="p-3">Order</th><th className="p-3">Customer</th><th className="p-3">Product</th><th className="p-3">Amount</th><th className="p-3">Payment</th><th className="p-3">Purchase</th></tr>
            </thead>
            <tbody>
              {data.items.map((o) => (
                <Fragment key={o.reference}>
                  <tr className="cursor-pointer border-b border-taupe-100 hover:bg-taupe-100/40" onClick={() => setOpen(open === o.reference ? null : o.reference)} aria-expanded={open === o.reference}>
                    <td className="p-3">{new Date(o.createdAt).toLocaleDateString()}</td>
                    <td className="p-3">{o.purchase?.orderNumber || '—'}</td>
                    <td className="p-3">{o.customerEmail}<span className="block text-xs text-charcoal-600">{o.checkoutMode === 'guest' ? 'Guest' : 'Registered'}</span></td>
                    <td className="p-3">{o.productName}</td>
                    <td className="p-3">{o.amountLabel}</td>
                    <td className="p-3">{o.reconciliationRequired ? 'Needs review' : o.paymentStatus}</td>
                    <td className="p-3">{o.purchase ? `${o.purchase.status}${o.purchase.claimed ? ' · claimed' : ''}${o.purchase.activationPending ? ' · awaiting activation' : ''}` : '—'}</td>
                  </tr>
                  {open === o.reference && (
                    <tr><td colSpan={7}><Detail reference={o.reference} onChanged={() => setReload((n) => n + 1)} /></td></tr>
                  )}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data?.pagination && <Pagination pagination={data.pagination} onPageChange={(page) => setFilters((f) => ({ ...f, page }))} />}
    </div>
  )
}
