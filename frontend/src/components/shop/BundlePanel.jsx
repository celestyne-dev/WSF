import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Award, BookOpen, CheckCircle2, ShoppingBag } from 'lucide-react'
import { startBundleCheckout } from '../../api/checkout'
import { pickDefaultPrice, selectedPriceOption } from '../../utils/money'
import CheckoutPriceSelector from '../ui/CheckoutPriceSelector'
import ReferralCodeField from '../checkout/ReferralCodeField'
import DiscountCodeField from '../checkout/DiscountCodeField'

// Batch D4: the course bundle section of a Shop product page. The server
// decides the price, the courses and what the buyer already owns; this
// panel only shows them and starts the same Paystack checkout as a course.
export default function BundlePanel({ purchase, action, onBuyClick }) {
  const [currency, setCurrency] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [overlap, setOverlap] = useState(null)
  const [discountCode, setDiscountCode] = useState(null)
  const prices = purchase.prices.filter((p) => p.checkoutAvailable !== false)
  const option = selectedPriceOption(prices, currency) || pickDefaultPrice(prices)
  const owned = purchase.programs.filter((p) => p.viewerHasAccess)

  async function buy(acknowledgeOwned = false) {
    onBuyClick?.()
    setBusy(true)
    setError(null)
    try {
      const { authorizationUrl } = await startBundleCheckout(purchase.targetSlug, { currency: option?.currency, acknowledgeOwned, discountCode })
      window.location.assign(authorizationUrl)
    } catch (err) {
      const code = err?.apiError?.code
      if (code === 'owned_programs_included') setOverlap(true)
      else setError(err?.message || 'Checkout could not start. Please try again.')
      setBusy(false)
    }
  }

  return (
    <section className="mt-6 border border-taupe-200 bg-ivory p-5" aria-labelledby="bundle-heading">
      <p className="font-serif text-2xl font-semibold text-charcoal" data-testid="bundle-price">{purchase.prices.map((x) => x.formatted).join(' / ')}</p>
      <h2 id="bundle-heading" className="mt-4 font-serif text-xl font-semibold text-charcoal">Courses in this bundle</h2>
      <ol className="mt-3 space-y-2">
        {purchase.programs.map((p) => (
          <li key={p.id} className="flex flex-wrap items-center gap-2 text-sm text-charcoal">
            <BookOpen size={15} className="text-burgundy-600" aria-hidden="true" />
            <Link to={`/learning/${p.slug}`} className="font-medium hover:underline">{p.title}</Link>
            {p.certificate && <span className="inline-flex items-center gap-1 text-xs text-charcoal-600"><Award size={12} aria-hidden="true" /> Certificate on completion</span>}
            {p.viewerHasAccess && <span className="inline-flex items-center gap-1 bg-taupe-100 px-2 py-0.5 text-xs font-semibold text-charcoal-600"><CheckCircle2 size={12} aria-hidden="true" /> You already have this course</span>}
          </li>
        ))}
      </ol>
      {purchase.notes?.map((n) => <p key={n} className="mt-3 text-xs text-charcoal-600">{n}</p>)}
      {purchase.accessTerms && <p className="mt-3 text-sm text-charcoal-600"><span className="font-semibold">Access: </span>{purchase.accessTerms}</p>}
      {purchase.disclosures && <p className="mt-2 text-sm text-charcoal-600">{purchase.disclosures}</p>}

      {action?.kind === 'owned' ? (
        <Link to={action.to} className="btn-primary mt-5 inline-flex">{action.label}</Link>
      ) : action?.kind === 'login' ? (
        <Link to="/login" state={{ from: `/shop/${purchase.targetSlug}` }} className="btn-primary mt-5 inline-flex">{action.label}</Link>
      ) : action?.kind === 'internal' ? (
        <Link to={action.to} onClick={onBuyClick} className="btn-primary mt-5 inline-flex"><ShoppingBag size={16} /> {action.label}</Link>
      ) : action?.kind === 'bundle' && purchase.viewerOwnsAll ? (
        <p className="mt-5 text-sm font-medium text-charcoal-600">You already have every course in this bundle, so there's nothing to buy. <Link to="/account/learning" className="font-semibold text-burgundy-600 hover:underline">Go to My Learning</Link></p>
      ) : action?.kind === 'bundle' ? (
        <div className="mt-5">
          {prices.length > 1 && <CheckoutPriceSelector prices={prices} selected={option?.currency} onSelect={setCurrency} size="sm" idPrefix="bundle" />}
          <DiscountCodeField kind="bundle" slug={purchase.targetSlug} currency={option?.currency} onChange={setDiscountCode} idPrefix="bundle-discount" />
          <ReferralCodeField idPrefix="bundle-referral" />
          {owned.length > 0 && (
            <p className="mt-3 text-sm text-charcoal-600">
              You already have {owned.length === 1 ? 'one of these courses' : `${owned.length} of these courses`}. The bundle price stays the same; it isn't reduced for courses you own.
            </p>
          )}
          {overlap ? (
            <div className="mt-3 border border-burgundy-200 bg-burgundy-50 p-3 text-sm text-charcoal" role="alert">
              <p>Please confirm: you'll pay the full bundle price even though you already have some of these courses. Your existing access and progress stay as they are.</p>
              <div className="mt-3 flex gap-3">
                <button type="button" className="btn-primary" disabled={busy} onClick={() => buy(true)}>Continue to payment</button>
                <button type="button" className="btn-secondary" disabled={busy} onClick={() => setOverlap(null)}>Cancel</button>
              </div>
            </div>
          ) : (
            <button type="button" className="btn-primary mt-3 inline-flex" disabled={busy || !option} onClick={() => buy(false)}>
              <ShoppingBag size={16} /> {busy ? 'Starting checkout…' : option ? `Buy bundle — ${option.formatted}` : 'Not available for checkout'}
            </button>
          )}
          {error && <p className="mt-2 text-sm font-medium text-burgundy-700" role="alert">{error}</p>}
        </div>
      ) : null}
    </section>
  )
}
