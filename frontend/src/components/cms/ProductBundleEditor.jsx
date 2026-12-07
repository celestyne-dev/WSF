import { useEffect, useState } from 'react'
import { toast } from 'react-toastify'
import { ArrowDown, ArrowUp, X } from 'lucide-react'
import { fetchProductBundle, saveProductBundle } from '../../api/products'
import { fetchAdminLearningPrograms } from '../../api/learning'
import { bundleFormToPayload, bundleToForm, BUNDLE_CURRENCIES } from '../../utils/bundleForm'

const input = 'w-full border border-taupe-300 px-3 py-2 text-sm focus:border-burgundy-500 focus:outline-none'

// Batch D4.2: the course bundle behind a Shop product. Saved separately
// from the product form (its own endpoint and version check). Partner
// courses can't be added: no approved allocation method exists yet.
export default function ProductBundleEditor({ productSlug }) {
  const [form, setForm] = useState(undefined)
  const [meta, setMeta] = useState(null)
  const [search, setSearch] = useState('')
  const [results, setResults] = useState([])
  const [errors, setErrors] = useState({})
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    let live = true
    fetchProductBundle(productSlug)
      .then((data) => { if (live) { setForm(bundleToForm(data)); setMeta(data) } })
      .catch(() => { if (live) setForm(null) })
    return () => { live = false }
  }, [productSlug])

  useEffect(() => {
    if (search.trim().length < 2) return undefined
    const t = setTimeout(() => {
      fetchAdminLearningPrograms({ query: search.trim(), pageSize: 10 })
        .then((r) => setResults(r.items || []))
        .catch(() => setResults([]))
    }, 250)
    return () => clearTimeout(t)
  }, [search])

  if (form === undefined) return <p className="text-sm text-charcoal-600">Loading bundle…</p>
  if (form === null) return <p className="text-sm text-burgundy-700">The bundle settings couldn&apos;t be loaded.</p>

  const set = (field, value) => setForm((f) => ({ ...f, [field]: value }))
  function move(index, delta) {
    const next = [...form.programs]
    const [row] = next.splice(index, 1)
    next.splice(index + delta, 0, row)
    set('programs', next)
  }

  async function save() {
    const { errors: errs, body } = bundleFormToPayload(form)
    setErrors(errs)
    if (Object.keys(errs).length) return
    setSaving(true)
    try {
      const data = await saveProductBundle(productSlug, body)
      setForm(bundleToForm(data))
      setMeta(data)
      toast.success('Bundle saved')
    } catch (err) {
      const api = err?.apiError
      const programs = api?.details?.programs
      setErrors({ server: api?.message || err.message, ...(programs ? { programs: Object.entries(programs).map(([id, r]) => `#${id}: ${r.join(' ')}`).join(' ') } : {}) })
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="space-y-4 border border-taupe-200 bg-taupe-50 p-4" data-testid="bundle-editor">
      <p className="text-xs text-charcoal-600">
        A bundle grants each listed course for one price. It isn&apos;t a learning path and adds no certificate of its own.
        Changes apply to purchases started afterwards; earlier buyers keep exactly what they bought.
        {meta?.purchaseCount > 0 && ` ${meta.purchaseCount} purchase(s) so far.`}
      </p>
      {meta?.onSaleProblem && <p className="border-l-2 border-amber-500 bg-amber-50 px-3 py-2 text-xs text-charcoal" role="note">Not on sale yet: {meta.onSaleProblem}</p>}

      <div>
        <p className="text-sm font-semibold text-charcoal">Courses (in order)</p>
        <ol className="mt-2 space-y-1">
          {form.programs.map((p, i) => (
            <li key={p.id} className="flex items-center gap-2 bg-white px-3 py-1.5 text-sm">
              <span className="flex-1">{p.title}{p.problem && <span className="ml-2 text-xs text-burgundy-700">({p.problem})</span>}</span>
              <button type="button" aria-label={`Move ${p.title} up`} disabled={i === 0} onClick={() => move(i, -1)}><ArrowUp size={14} /></button>
              <button type="button" aria-label={`Move ${p.title} down`} disabled={i === form.programs.length - 1} onClick={() => move(i, 1)}><ArrowDown size={14} /></button>
              <button type="button" aria-label={`Remove ${p.title}`} onClick={() => set('programs', form.programs.filter((x) => x.id !== p.id))}><X size={14} /></button>
            </li>
          ))}
        </ol>
        <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search courses to add…" className={`${input} mt-2`} aria-label="Search courses to add" />
        {search.trim().length >= 2 && results.length > 0 && (
          <div className="mt-1 flex flex-wrap gap-1.5 border border-taupe-200 bg-white p-2">
            {results.filter((r) => !form.programs.some((p) => p.id === Number(r.id))).map((r) => (
              <button key={r.id} type="button" className="bg-taupe-100 px-2.5 py-1 text-xs font-medium hover:bg-plum-600 hover:text-ivory"
                onClick={() => { set('programs', [...form.programs, { id: Number(r.id), title: r.title }]); setSearch(''); setResults([]) }}>
                {r.title}
              </button>
            ))}
          </div>
        )}
        {errors.programs && <p className="mt-1 text-xs text-burgundy-700" role="alert">{errors.programs}</p>}
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        {BUNDLE_CURRENCIES.map((c) => (
          <label key={c} className="text-sm text-charcoal">Price ({c})
            <input value={form.prices[c]} onChange={(e) => set('prices', { ...form.prices, [c]: e.target.value })} placeholder="leave blank if not sold in this currency" className={input} inputMode="decimal" />
            {errors[`price${c}`] && <span className="text-xs text-burgundy-700">{errors[`price${c}`]}</span>}
          </label>
        ))}
      </div>
      {errors.prices && <p className="text-xs text-burgundy-700" role="alert">{errors.prices}</p>}
      <p className="text-xs text-charcoal-600">These prices are what the buyer pays; the product&apos;s own price fields aren&apos;t used for a bundle. No proration for courses a buyer already owns.</p>

      <label className="block text-sm text-charcoal">Checkout
        <select value={form.checkoutMode} onChange={(e) => set('checkoutMode', e.target.value)} className={input}>
          <option value="account">Signed-in buyers only</option>
          <option value="purchase_first">Guests can buy first, then activate with an account</option>
        </select>
      </label>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="text-sm text-charcoal">Available from (UTC, optional)
          <input type="datetime-local" value={form.availableFrom} onChange={(e) => set('availableFrom', e.target.value)} className={input} />
        </label>
        <label className="text-sm text-charcoal">Available until (UTC, optional)
          <input type="datetime-local" value={form.availableUntil} onChange={(e) => set('availableUntil', e.target.value)} className={input} />
        </label>
      </div>
      <label className="block text-sm text-charcoal">Access terms (shown to buyers)
        <textarea rows={2} value={form.accessTerms} onChange={(e) => set('accessTerms', e.target.value)} className={input} />
      </label>
      <label className="block text-sm text-charcoal">Disclosures (shown to buyers)
        <textarea rows={2} value={form.disclosures} onChange={(e) => set('disclosures', e.target.value)} className={input} />
      </label>
      {errors.server && <p className="text-sm text-burgundy-700" role="alert">{errors.server}</p>}
      <button type="button" className="btn-primary" disabled={saving} onClick={save}>{saving ? 'Saving…' : 'Save bundle'}</button>
    </div>
  )
}
