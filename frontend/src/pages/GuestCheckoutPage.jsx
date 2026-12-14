import { useEffect, useRef, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { useSelector } from 'react-redux'
import { Lock, ShieldCheck } from 'lucide-react'
import { fetchResourceBySlug } from '../api/resources'
import { fetchCheckoutSettings, startBundleCheckout, startCourseCheckout, startGuestCheckout } from '../api/checkout'
import { fetchProductBySlug } from '../api/products'
import ReferralCodeField from '../components/checkout/ReferralCodeField'
import DiscountCodeField from '../components/checkout/DiscountCodeField'
import { fetchLearningProgramBySlug } from '../api/learning'
import CheckoutPriceSelector from '../components/ui/CheckoutPriceSelector'
import EmptyState from '../components/ui/EmptyState'
import MediaImage from '../components/ui/MediaImage'
import PageLoader from '../components/ui/PageLoader'
import useSeo from '../hooks/useSeo'
import useNoReferrer from '../hooks/useNoReferrer'
import { trackEvent } from '../utils/analytics'
import { fieldErrorsFrom, validateGuestCheckout } from '../utils/checkout'
import { PRICE_UNAVAILABLE_LABEL, UNAVAILABLE_CURRENCY_MESSAGE, pickDefaultPrice, selectedPriceOption } from '../utils/money'
import PartnerPurchaseDisclosure from '../components/learning/PartnerPurchaseDisclosure'

// Guest checkout (backend app/api/v1/checkout.py). Asks only for what a
// digital purchase needs: an email for delivery, an optional name for the
// receipt, Terms + age confirmation. No password, no account, no phone,
// no address. Card details are entered on Paystack's hosted page only.
const fieldClass = 'w-full border border-taupe-300 bg-white px-3 py-2.5 text-sm text-charcoal focus:border-burgundy-500 focus:outline-none aria-[invalid=true]:border-burgundy-600'

function FieldError({ id, message }) {
  if (!message) return null
  return <p id={id} className="mt-1 text-xs font-medium text-burgundy-700">{message}</p>
}

// Courses (purchase first): the same form; the order summary comes from the
// programme's server-side purchase info (price of its linked Product).
function courseAsItem(program) {
  if (!program) return null
  if (!program.purchase || program.purchase.checkoutMode !== 'purchase_first') return { ...program, name: program.title, guestOk: false, isCourse: true }
  const p = program.purchase
  return {
    slug: program.slug, name: program.title, isCourse: true, guestOk: true, coverMedia: program.heroMedia,
    type: 'Online course', fileFormat: null, accessType: 'premium', defaultCurrency: p.currency, partner: p.partner || null,
    prices: [{ currency: p.currency, amountMinor: p.amountMinor, formatted: p.formatted, checkoutAvailable: p.checkoutAvailable, paymentMethods: [] }],
  }
}

// Batch D4: a course bundle sold as a Shop product (purchase first only).
function bundleAsItem(product) {
  const p = product?.purchase
  if (!p || p.destination !== 'bundle') return null
  return {
    slug: product.slug, name: product.name, isCourse: true, isBundle: true, guestOk: p.checkoutMode === 'purchase_first',
    coverMedia: product.coverMedia, type: 'Course bundle', fileFormat: null, accessType: 'premium',
    defaultCurrency: (p.prices[0] || {}).currency, partner: null, programs: p.programs || [],
    prices: p.prices.map((x) => ({ ...x, paymentMethods: [] })),
  }
}

export default function GuestCheckoutPage({ kind = 'resource' }) {
  const { slug } = useParams()
  const [params] = useSearchParams()
  const signedIn = Boolean(useSelector((s) => s.auth?.accessToken))
  const [resource, setResource] = useState(undefined)
  const [settings, setSettings] = useState(null)
  const [currency, setCurrency] = useState(params.get('currency') || null)
  const [form, setForm] = useState({ email: '', name: '', termsAccepted: false, ageConfirmed: false, newsletterOptIn: false })
  const [errors, setErrors] = useState({})
  const [formError, setFormError] = useState(null)
  const [submitting, setSubmitting] = useState(false)
  const [discountCode, setDiscountCode] = useState(null)
  const submitted = useRef(false)

  useSeo({ title: 'Checkout | Women Shaping Futures', robots: 'noindex, nofollow' })
  useNoReferrer()

  useEffect(() => {
    let active = true
    const loadItem = kind === 'course'
      ? fetchLearningProgramBySlug(slug).then(courseAsItem)
      : kind === 'bundle'
        ? fetchProductBySlug(slug).then(bundleAsItem)
        : fetchResourceBySlug(slug, { publicView: true }).then((r) => r && { ...r, guestOk: r.guestCheckout })
    Promise.all([loadItem, fetchCheckoutSettings()])
      .then(([r, s]) => { if (active) { setResource(r); setSettings(s) } })
      .catch(() => active && setResource(null))
    return () => { active = false }
  }, [slug, kind])

  if (resource === undefined) return <PageLoader />
  if (!resource || (!resource.isCourse && resource.accessType !== 'premium')) {
    return <EmptyState title="This item isn't available" description="It may have been removed or isn't sold online." />
  }
  if (!resource.guestOk) {
    return (
      <EmptyState
        title="Sign in to buy this item"
        description="This purchase needs a free Women Shaping Futures account."
        action={<Link to={resource.isCourse ? `/learning/${resource.slug}` : `/resources/${resource.slug}`} className="btn-primary mt-4 inline-flex">Back to the item</Link>}
      />
    )
  }

  const option = selectedPriceOption(resource.prices, currency, resource.defaultCurrency)
    || pickDefaultPrice(resource.prices, resource.defaultCurrency)
  // Same rule as the item pages: a price that can't be checked out right
  // now (or no publicly offered price at all) is shown, never payable. The
  // server re-checks and rejects regardless.
  const payable = Boolean(option) && option.checkoutAvailable !== false
  const minimumAge = settings?.minimumAge || 16

  function update(key, value) {
    setForm((f) => ({ ...f, [key]: value }))
    if (errors[key]) setErrors((e) => ({ ...e, [key]: undefined }))
  }

  async function submit(e) {
    e.preventDefault()
    if (submitted.current || !payable) return // double-click / double-submit guard
    const found = validateGuestCheckout(form, minimumAge)
    setErrors(found)
    setFormError(null)
    if (Object.keys(found).length) {
      setFormError('Please check the highlighted fields.')
      return
    }
    submitted.current = true
    setSubmitting(true)
    trackEvent('guest_checkout_submit', { resourceSlug: resource.slug })
    try {
      const payload = { ...form, currency: option?.currency, discountCode: discountCode || undefined }
      const { authorizationUrl } = resource.isBundle
        ? await startBundleCheckout(resource.slug, { form: payload, currency: payload.currency })
        : resource.isCourse
          ? await startCourseCheckout(resource.slug, payload)
          : await startGuestCheckout(resource.slug, payload)
      window.location.assign(authorizationUrl) // Paystack's hosted, secure page
    } catch (err) {
      submitted.current = false
      setSubmitting(false)
      const details = err?.response?.data?.error?.details
      if (details) setErrors(fieldErrorsFrom(details))
      setFormError(err?.response?.data?.error?.message || 'We couldn\'t start a secure checkout. Please try again.')
    }
  }

  const type = [resource.type, resource.fileFormat].filter(Boolean).join(' · ')

  return (
    <div className="container-editorial py-10 sm:py-14">
      <h1 className="font-serif text-3xl font-semibold text-charcoal sm:text-4xl">{settings?.checkoutHeading || 'Secure checkout'}</h1>
      {settings?.checkoutIntro && <p className="mt-3 max-w-2xl text-charcoal-600">{settings.checkoutIntro}</p>}

      <div className="mt-8 grid gap-8 lg:grid-cols-[1fr_minmax(0,26rem)] lg:items-start">
        <form onSubmit={submit} noValidate className="order-2 border border-taupe-200 bg-white p-5 sm:p-7 lg:order-1" aria-describedby={formError ? 'checkout-error' : undefined}>
          <h2 className="font-serif text-xl font-semibold text-charcoal">Your details</h2>
          <p className="mt-1 text-sm text-charcoal-600">
            We&apos;ll send your receipt and download link here. No account or password needed.
          </p>
          {!signedIn && (
            <p className="mt-2 text-sm text-charcoal-600/80">
              Already have an account?{' '}
              <Link to="/login" state={{ from: resource.isBundle ? `/shop/${resource.slug}` : resource.isCourse ? `/learning/${resource.slug}` : `/resources/${resource.slug}` }} className="font-semibold text-burgundy-600 hover:underline">Sign in</Link>
            </p>
          )}

          <div className="mt-6 space-y-5">
            <div>
              <label htmlFor="checkout-email" className="mb-1 block text-sm font-medium text-charcoal">Email address</label>
              <input id="checkout-email" type="email" autoComplete="email" inputMode="email" required value={form.email}
                onChange={(e) => update('email', e.target.value)} className={fieldClass}
                aria-invalid={Boolean(errors.email)} aria-describedby={errors.email ? 'checkout-email-error' : undefined} />
              <FieldError id="checkout-email-error" message={errors.email} />
            </div>
            <div>
              <label htmlFor="checkout-name" className="mb-1 block text-sm font-medium text-charcoal">
                Full name <span className="font-normal text-charcoal-600/70">(optional, for your receipt)</span>
              </label>
              <input id="checkout-name" type="text" autoComplete="name" value={form.name} maxLength={200}
                onChange={(e) => update('name', e.target.value)} className={fieldClass}
                aria-invalid={Boolean(errors.name)} aria-describedby={errors.name ? 'checkout-name-error' : undefined} />
              <FieldError id="checkout-name-error" message={errors.name} />
            </div>

            <fieldset className="space-y-3">
              <legend className="sr-only">Agreements</legend>
              <div>
                <label className="flex items-start gap-2.5 text-sm text-charcoal">
                  <input type="checkbox" className="mt-1" checked={form.termsAccepted} onChange={(e) => update('termsAccepted', e.target.checked)}
                    aria-invalid={Boolean(errors.termsAccepted)} aria-describedby={errors.termsAccepted ? 'checkout-terms-error' : undefined} />
                  <span>I accept the <Link to="/terms" target="_blank" className="font-semibold text-burgundy-600 hover:underline">Terms</Link>.</span>
                </label>
                <FieldError id="checkout-terms-error" message={errors.termsAccepted} />
              </div>
              <div>
                <label className="flex items-start gap-2.5 text-sm text-charcoal">
                  <input type="checkbox" className="mt-1" checked={form.ageConfirmed} onChange={(e) => update('ageConfirmed', e.target.checked)}
                    aria-invalid={Boolean(errors.ageConfirmed)} aria-describedby={errors.ageConfirmed ? 'checkout-age-error' : undefined} />
                  <span>I confirm that I am at least {minimumAge} years old.</span>
                </label>
                <FieldError id="checkout-age-error" message={errors.ageConfirmed} />
              </div>
              <label className="flex items-start gap-2.5 text-sm text-charcoal-600">
                <input type="checkbox" className="mt-1" checked={form.newsletterOptIn} onChange={(e) => update('newsletterOptIn', e.target.checked)} />
                <span>Optional: also send me WSF Weekly. We&apos;ll email you a link to confirm; you can unsubscribe at any time.</span>
              </label>
            </fieldset>
            <p className="text-xs leading-relaxed text-charcoal-600/80">
              We use your details to process this order and deliver your purchase, as described in our{' '}
              <Link to="/privacy" target="_blank" className="font-semibold text-burgundy-600 hover:underline">Privacy Policy</Link>.
              Payment is handled by Paystack; WSF never sees or stores your card details.
            </p>
          </div>

          {formError && <p id="checkout-error" role="alert" className="mt-5 text-sm font-medium text-burgundy-700">{formError}</p>}
          {!payable && <p role="status" className="mt-5 text-sm text-charcoal-600">{UNAVAILABLE_CURRENCY_MESSAGE}</p>}
          <button type="submit" disabled={submitting || !payable} aria-busy={submitting} className="btn-primary mt-6 w-full justify-center disabled:opacity-60 sm:w-auto">
            <Lock size={16} /> {submitting ? 'Opening secure payment…' : 'Proceed to secure payment'}
          </button>
          <p className="mt-3 flex items-center gap-1.5 text-xs text-charcoal-600/80">
            <ShieldCheck size={14} aria-hidden="true" /> Secure payment by Paystack
          </p>
        </form>

        <aside aria-labelledby="order-summary" className="order-1 border border-taupe-200 bg-cream p-5 sm:p-6 lg:order-2">
          <h2 id="order-summary" className="font-serif text-xl font-semibold text-charcoal">Order summary</h2>
          <div className="mt-4 flex gap-4">
            {resource.coverMedia && (
              <MediaImage media={resource.coverMedia} alt="" className="h-24 w-20 shrink-0 object-cover" sizes="80px" />
            )}
            <div>
              <p className="font-semibold text-charcoal">{resource.name}</p>
              {type && <p className="mt-0.5 text-xs uppercase tracking-wide text-charcoal-600">{type}</p>}
              <p className="mt-2 text-xs text-charcoal-600">
                {resource.isCourse
                  ? 'Online course — after payment we email you a link to activate it with a free account (needed for your progress and certificate).'
                  : 'Digital download — delivered instantly after payment, plus a link by email.'}
              </p>
            </div>
          </div>
          {resource.isCourse && resource.partner && <div className="mt-4"><PartnerPurchaseDisclosure partner={resource.partner} compact /></div>}
          <div className="mt-5 border-t border-taupe-200 pt-4">
            <CheckoutPriceSelector prices={resource.prices} selected={option?.currency} onSelect={setCurrency} size="sm" idPrefix="checkout" />
            <DiscountCodeField kind={resource.isBundle ? 'bundle' : resource.isCourse ? 'course' : 'resource'} slug={resource.slug} currency={option?.currency} onChange={setDiscountCode} idPrefix="guest-discount" />
            <ReferralCodeField idPrefix="guest-referral" />
            <dl className="mt-3 flex items-center justify-between border-t border-taupe-200 pt-3 text-sm">
              <dt className="font-semibold text-charcoal">Total payable</dt>
              <dd className="font-semibold text-charcoal">{option?.formatted || PRICE_UNAVAILABLE_LABEL}</dd>
            </dl>
            <p className="mt-1 text-xs text-charcoal-600/80">No shipping. No extra fees are added by WSF.</p>
          </div>
        </aside>
      </div>
    </div>
  )
}
