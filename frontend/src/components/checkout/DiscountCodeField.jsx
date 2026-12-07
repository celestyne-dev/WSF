import { useEffect, useState } from 'react'
import { fetchCheckoutSettings, quoteDiscount } from '../../api/checkout'

// Batch D5: optional discount code entry. Shown only while discount codes
// are switched on. "Apply" asks the server for a preview (original price,
// discount, amount to pay); the checkout itself re-checks the code and
// only the server's result is ever charged. onChange(code | null).
export default function DiscountCodeField({ kind, slug, currency, onChange, idPrefix = 'discount' }) {
  const [enabled, setEnabled] = useState(false)
  const [text, setText] = useState('')
  const [quote, setQuote] = useState(null)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    let live = true
    fetchCheckoutSettings().then((s) => { if (live) setEnabled(!!s?.discountCodesEnabled) }).catch(() => {})
    return () => { live = false }
  }, [])

  // A different currency needs a new preview.
  const shown = quote && quote.currency === currency ? quote : null
  if (!enabled) return null

  async function apply(event) {
    event?.preventDefault()
    if (!text.trim()) return
    setBusy(true)
    setError(null)
    try {
      const result = await quoteDiscount({ kind, slug, currency, code: text.trim() })
      setQuote(result)
      onChange?.(result.code)
    } catch (err) {
      setQuote(null)
      onChange?.(null)
      setError(err?.apiError?.message || err?.message || 'That code can’t be used.')
    } finally {
      setBusy(false)
    }
  }

  function remove() {
    setQuote(null)
    setText('')
    setError(null)
    onChange?.(null)
  }

  return (
    <div className="mt-3 text-sm" data-testid="discount-field">
      {shown ? (
        <dl className="grid grid-cols-2 gap-1 border border-taupe-200 bg-white p-3">
          <dt className="text-charcoal-600">Price</dt><dd className="text-right">{shown.originalFormatted}</dd>
          <dt className="text-charcoal-600">Discount ({shown.code})</dt><dd className="text-right">−{shown.discountFormatted}</dd>
          <dt className="font-semibold text-charcoal">To pay ({shown.currency})</dt><dd className="text-right font-semibold">{shown.payableFormatted}</dd>
          <dd className="col-span-2"><button type="button" onClick={remove} className="text-xs font-semibold text-burgundy-600 hover:underline">Remove code</button></dd>
        </dl>
      ) : (
        <div className="flex flex-wrap items-end gap-2">
          <label htmlFor={`${idPrefix}-code`} className="block flex-1">
            <span className="text-xs font-medium text-charcoal-600">Discount code (optional)</span>
            <input id={`${idPrefix}-code`} value={text} onChange={(e) => setText(e.target.value)} autoComplete="off"
              className="mt-1 w-full border border-taupe-300 px-3 py-2 uppercase focus:border-burgundy-500 focus:outline-none" />
          </label>
          <button type="button" onClick={apply} disabled={busy || !text.trim()} className="btn-secondary !py-2 disabled:opacity-60">
            {busy ? 'Checking…' : 'Apply'}
          </button>
        </div>
      )}
      {quote && !shown && <p className="mt-1 text-xs text-charcoal-600">Apply the code again for this currency.</p>}
      {error && <p className="mt-1 text-xs font-medium text-burgundy-700" role="alert">{error}</p>}
    </div>
  )
}
