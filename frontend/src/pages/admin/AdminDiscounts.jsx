import { Fragment, useEffect, useState } from 'react'
import { useSelector } from 'react-redux'
import { toast } from 'react-toastify'
import {
  createDiscountCode, downloadDiscountCsv, fetchDiscountCodes, fetchDiscountRedemptions, updateDiscountCode,
} from '../../api/adminCommerce'
import { fetchAdminLearningPrograms } from '../../api/learning'
import { fetchProductBundle } from '../../api/products'
import { fetchResources } from '../../api/resources'
import { hasPermission } from '../../utils/permissions'
import { minorToAmountString } from '../../utils/money'
import { discountFormToPayload, discountToForm, bpsToPercent } from '../../utils/discountForm'

// Batch D5: Studio > Shop > Discount codes. Codes apply only to WSF
// resources, courses and course bundles on the WSF checkout; never to
// Circle, Lifetime or partner courses. Editing changes future checkouts
// only; every past order keeps the discount it was sold with.
const field = 'border border-taupe-300 px-3 py-2 text-sm focus:border-burgundy-500 focus:outline-none'

function valueLabel(d) {
  if (d.kind === 'percentage') return `${bpsToPercent(d.percentBps)}%`
  return Object.entries(d.fixedAmounts || {}).map(([c, v]) => `${c} ${minorToAmountString(v, 2)}`).join(' / ')
}

function TargetPicker({ targets, onChange }) {
  const [type, setType] = useState('course')
  const [query, setQuery] = useState('')
  const [results, setResults] = useState([])
  const [error, setError] = useState(null)

  async function search() {
    setError(null)
    try {
      if (type === 'course') {
        const r = await fetchAdminLearningPrograms({ query, pageSize: 10 })
        setResults((r.items || []).map((p) => ({ type, id: Number(p.id), label: p.title })))
      } else if (type === 'resource') {
        const r = await fetchResources({ q: query, pageSize: 10 })
        setResults((r.items || []).filter((x) => x.accessType === 'premium').map((x) => ({ type, id: Number(x.id), label: x.name })))
      } else {
        const b = await fetchProductBundle(query.trim())
        setResults(b?.configured ? [{ type, id: b.id, label: `Bundle: ${query.trim()}` }] : [])
        if (!b?.configured) setError('That product has no bundle.')
      }
    } catch {
      setResults([])
      setError('Nothing found.')
    }
  }

  return (
    <div className="space-y-2">
      <ul className="flex flex-wrap gap-1.5">
        {targets.map((t) => (
          <li key={`${t.type}:${t.id}`} className="bg-taupe-100 px-2 py-1 text-xs">
            {t.label || `${t.type} #${t.id}`}{' '}
            <button type="button" aria-label={`Remove ${t.type} ${t.id}`} onClick={() => onChange(targets.filter((x) => !(x.type === t.type && x.id === t.id)))}>×</button>
          </li>
        ))}
      </ul>
      <div className="flex flex-wrap gap-2">
        <select className={field} value={type} onChange={(e) => setType(e.target.value)} aria-label="Item type">
          <option value="course">Course</option>
          <option value="resource">Premium resource</option>
          <option value="bundle">Bundle (product slug)</option>
        </select>
        <input className={`${field} flex-1`} value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search" aria-label="Search items" />
        <button type="button" className="btn-secondary !py-2 text-xs" onClick={search}>Find</button>
      </div>
      {error && <p className="text-xs text-burgundy-700">{error}</p>}
      {results.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {results.filter((r) => !targets.some((t) => t.type === r.type && t.id === r.id)).map((r) => (
            <button key={`${r.type}:${r.id}`} type="button" className="bg-white px-2 py-1 text-xs ring-1 ring-taupe-300 hover:bg-plum-600 hover:text-ivory"
              onClick={() => { onChange([...targets, r]); setResults([]) }}>{r.label}</button>
          ))}
        </div>
      )}
    </div>
  )
}

function Editor({ initial, onSaved, onCancel }) {
  const isNew = !initial
  const [form, setForm] = useState(() => discountToForm(initial))
  const [errors, setErrors] = useState({})
  const [saving, setSaving] = useState(false)
  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }))

  async function save() {
    const { errors: errs, body } = discountFormToPayload(form, { isNew })
    setErrors(errs)
    if (Object.keys(errs).length) return
    body.targets = body.targets.map(({ type, id }) => ({ type, id }))
    setSaving(true)
    try {
      const saved = isNew ? await createDiscountCode(body) : await updateDiscountCode(initial.id, body)
      toast.success('Discount code saved')
      onSaved(saved)
    } catch (err) {
      const api = err?.apiError
      setErrors({ server: api?.message || err.message, details: api?.details ? JSON.stringify(api.details) : null })
    } finally {
      setSaving(false)
    }
  }

  const err = (k) => errors[k] && <span className="block text-xs text-burgundy-700">{errors[k]}</span>
  return (
    <div className="space-y-3 border border-taupe-200 bg-taupe-50 p-4 text-sm" data-testid="discount-editor">
      <div className="grid gap-3 sm:grid-cols-2">
        <label>Code<input className={`${field} w-full uppercase`} value={form.code} onChange={(e) => set('code', e.target.value)} />{err('code')}</label>
        <label>Internal name<input className={`${field} w-full`} value={form.label} onChange={(e) => set('label', e.target.value)} />{err('label')}</label>
        <label>Status
          <select className={`${field} w-full`} value={form.status} onChange={(e) => set('status', e.target.value)}>
            <option value="disabled">Disabled</option><option value="enabled">Enabled</option>
          </select>
        </label>
        <label>Type
          <select className={`${field} w-full`} value={form.kind} onChange={(e) => set('kind', e.target.value)}>
            <option value="percentage">Percentage</option><option value="fixed">Fixed amount (per currency)</option>
          </select>
        </label>
        {form.kind === 'percentage' ? (
          <label>Percentage off<input className={`${field} w-full`} value={form.percent} onChange={(e) => set('percent', e.target.value)} placeholder="e.g. 10 or 12.5" inputMode="decimal" />{err('percent')}</label>
        ) : (
          <div>
            <span>Amount off</span>
            <div className="flex gap-2">
              {['KES', 'USD'].map((c) => <input key={c} aria-label={`Amount off ${c}`} className={`${field} w-full`} placeholder={c} value={form.fixed[c]} onChange={(e) => set('fixed', { ...form.fixed, [c]: e.target.value })} inputMode="decimal" />)}
            </div>
            {err('fixed')}
            <span className="text-xs text-charcoal-600">A KES amount is never used for a USD purchase.</span>
          </div>
        )}
        <div>
          <span>Currencies</span>
          <div className="flex gap-3">
            {['KES', 'USD'].map((c) => (
              <label key={c} className="flex items-center gap-1"><input type="checkbox" checked={form.currencies.includes(c)}
                onChange={(e) => set('currencies', e.target.checked ? [...form.currencies, c] : form.currencies.filter((x) => x !== c))} /> {c}</label>
            ))}
          </div>
          <span className="text-xs text-charcoal-600">None ticked = both.</span>
        </div>
        <label>Starts (UTC, optional)<input type="datetime-local" className={`${field} w-full`} value={form.startsAt} onChange={(e) => set('startsAt', e.target.value)} /></label>
        <label>Ends (UTC, optional)<input type="datetime-local" className={`${field} w-full`} value={form.endsAt} onChange={(e) => set('endsAt', e.target.value)} /></label>
        <label>Total uses (blank = no limit)<input className={`${field} w-full`} value={form.maxRedemptions} onChange={(e) => set('maxRedemptions', e.target.value)} inputMode="numeric" />{err('maxRedemptions')}</label>
        <label>Uses per customer (blank = no limit)<input className={`${field} w-full`} value={form.maxPerCustomer} onChange={(e) => set('maxPerCustomer', e.target.value)} inputMode="numeric" />{err('maxPerCustomer')}</label>
        <div>
          <span>Minimum price (optional)</span>
          <div className="flex gap-2">
            {['KES', 'USD'].map((c) => <input key={c} aria-label={`Minimum ${c}`} className={`${field} w-full`} placeholder={c} value={form.minimum[c]} onChange={(e) => set('minimum', { ...form.minimum, [c]: e.target.value })} inputMode="decimal" />)}
          </div>
          {err('minimum')}
        </div>
      </div>
      <fieldset className="space-y-1">
        <legend className="font-medium">Applies to</legend>
        <label className="mr-4"><input type="radio" checked={form.scope === 'all'} onChange={() => set('scope', 'all')} /> Every WSF resource, course and bundle</label>
        <label><input type="radio" checked={form.scope === 'selected'} onChange={() => set('scope', 'selected')} /> Selected items</label>
        {form.scope === 'selected' && <TargetPicker targets={form.targets} onChange={(t) => set('targets', t)} />}
        {err('targets')}
        <p className="text-xs text-charcoal-600">Never applies to Circle, Lifetime or partner courses.</p>
      </fieldset>
      <fieldset className="space-y-1">
        <legend className="font-medium">Eligibility</legend>
        <label className="block"><input type="checkbox" checked={form.firstPurchaseOnly} onChange={(e) => set('firstPurchaseOnly', e.target.checked)} /> First purchase only</label>
        <label className="block"><input type="checkbox" checked={form.restrictedToAccounts} onChange={(e) => set('restrictedToAccounts', e.target.checked)} /> Only these accounts</label>
        {form.restrictedToAccounts && (
          <textarea aria-label="Account emails" className={`${field} w-full`} rows={2} value={form.accountEmails} onChange={(e) => set('accountEmails', e.target.value)}
            placeholder={initial?.accountCount ? `${initial.accountCount} account(s) set; list emails to replace them` : 'one email per line'} />
        )}
        {err('accountEmails')}
        <p className="text-xs text-charcoal-600">First-purchase, per-customer and account-only codes need a signed-in buyer (guests can&apos;t prove them).</p>
        <label className="block"><input type="checkbox" checked={form.refundRestoresUse} onChange={(e) => set('refundRestoresUse', e.target.checked)} /> A full refund gives the use back</label>
      </fieldset>
      {errors.server && <p className="text-sm text-burgundy-700" role="alert">{errors.server}{errors.details && <span className="block text-xs">{errors.details}</span>}</p>}
      <div className="flex gap-2">
        <button type="button" className="btn-primary" disabled={saving} onClick={save}>{saving ? 'Saving…' : 'Save code'}</button>
        <button type="button" className="btn-secondary" onClick={onCancel}>Cancel</button>
      </div>
    </div>
  )
}

function Redemptions({ code }) {
  const [data, setData] = useState(null)
  useEffect(() => { fetchDiscountRedemptions(code.id).then(setData).catch(() => setData(false)) }, [code.id])
  if (data === null) return <p className="p-3 text-sm">Loading…</p>
  if (data === false) return <p className="p-3 text-sm text-burgundy-700">Couldn&apos;t load redemptions.</p>
  async function exportCsv() {
    const blob = await downloadDiscountCsv(code.id)
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `discount-${code.code.toLowerCase()}.csv`
    a.click()
    URL.revokeObjectURL(url)
  }
  return (
    <div className="space-y-2 bg-taupe-100/40 p-3 text-xs">
      <p>
        {Object.entries(data.totals.byStatus).map(([s, n]) => `${s}: ${n}`).join(' · ') || 'No uses yet.'}
      </p>
      {Object.entries(data.totals.byCurrency).map(([cur, t]) => (
        <p key={cur}><strong>{cur}</strong>: {t.sales} verified sale(s), discounts {t.discountFormatted}, charged {t.chargedFormatted}</p>
      ))}
      {data.redemptions.length > 0 && (
        <table className="w-full text-left">
          <thead><tr><th>Reference</th><th>Item</th><th>Status</th><th>Discount</th><th>Charged</th><th>Date</th></tr></thead>
          <tbody>
            {data.redemptions.map((r) => (
              <tr key={r.reference}><td className="font-mono">{r.reference}</td><td>{r.item}</td><td>{r.status}{r.late ? ' (late)' : ''}</td>
                <td>{r.discountFormatted}</td><td>{r.chargedFormatted}</td><td>{new Date(r.createdAt).toLocaleString()}</td></tr>
            ))}
          </tbody>
        </table>
      )}
      <button type="button" className="btn-secondary !py-1 text-xs" onClick={exportCsv}>Export CSV</button>
    </div>
  )
}

export default function AdminDiscounts() {
  const user = useSelector((s) => s.auth?.user)
  const canManage = hasPermission(user, 'finance.manage')
  const [codes, setCodes] = useState(null)
  const [editing, setEditing] = useState(null)
  const [open, setOpen] = useState(null)
  const [reload, setReload] = useState(0)

  useEffect(() => {
    let live = true
    fetchDiscountCodes().then((d) => live && setCodes(d)).catch(() => live && setCodes(false))
    return () => { live = false }
  }, [reload])

  return (
    <div>
      <h1 className="font-serif text-2xl font-semibold text-charcoal">Discount codes</h1>
      <p className="mt-1 text-sm text-charcoal-600">
        One code per checkout, checked by the server. The code&apos;s discount never changes a product&apos;s price, and every order keeps the discount it was sold with.
        Codes only work while discount codes are switched on in Finance (commerce activation).
      </p>
      {canManage && !editing && <button type="button" className="btn-primary mt-4" onClick={() => setEditing('new')}>New discount code</button>}
      {editing && (
        <div className="mt-4">
          <Editor initial={editing === 'new' ? null : editing} onCancel={() => setEditing(null)}
            onSaved={() => { setEditing(null); setReload((n) => n + 1) }} />
        </div>
      )}
      {codes === null ? <p className="mt-6 text-sm">Loading…</p> : codes === false ? <p className="mt-6 text-sm text-burgundy-700">Couldn&apos;t load discount codes.</p> : (
        <table className="mt-6 w-full border border-taupe-200 bg-white text-left text-sm">
          <thead className="bg-taupe-100 text-xs uppercase text-charcoal-600">
            <tr><th className="p-2">Code</th><th className="p-2">Name</th><th className="p-2">Value</th><th className="p-2">Status</th><th className="p-2">Used</th><th className="p-2" /></tr>
          </thead>
          <tbody>
            {codes.length === 0 && <tr><td colSpan={6} className="p-4 text-charcoal-600">No discount codes yet.</td></tr>}
            {codes.map((c) => (
              <Fragment key={c.id}>
                <tr className="border-t border-taupe-200">
                  <td className="p-2 font-mono">{c.code}</td><td className="p-2">{c.label}</td><td className="p-2">{valueLabel(c)}</td>
                  <td className="p-2">{c.status}</td>
                  <td className="p-2">{c.totals.used}{c.maxRedemptions ? ` / ${c.maxRedemptions}` : ''}</td>
                  <td className="p-2 text-right">
                    <button type="button" className="text-xs font-semibold text-burgundy-600" onClick={() => setOpen(open === c.id ? null : c.id)}>Redemptions</button>
                    {canManage && <button type="button" className="ml-3 text-xs font-semibold text-burgundy-600" onClick={() => setEditing({ ...c, accountEmails: '' })}>Edit</button>}
                    {canManage && (
                      <button type="button" className="ml-3 text-xs font-semibold text-burgundy-600"
                        onClick={async () => { await updateDiscountCode(c.id, { status: c.status === 'enabled' ? 'disabled' : 'enabled', expectedUpdatedAt: c.updatedAt }).catch((e) => toast.error(e?.apiError?.message || 'That didn’t work.')); setReload((n) => n + 1) }}>
                        {c.status === 'enabled' ? 'Disable' : 'Enable'}
                      </button>
                    )}
                  </td>
                </tr>
                {open === c.id && <tr><td colSpan={6}><Redemptions code={c} /></td></tr>}
              </Fragment>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}
