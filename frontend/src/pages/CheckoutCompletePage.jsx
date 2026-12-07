import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { CheckCircle2, Clock, Download, XCircle } from 'lucide-react'
import { fetchCheckoutSettings, fetchGuestPayment, guestDownload } from '../api/checkout'
import PageLoader from '../components/ui/PageLoader'
import useSeo from '../hooks/useSeo'
import useNoReferrer from '../hooks/useNoReferrer'
import { trackEvent } from '../utils/analytics'
import { checkoutStatePresentation, nextPollDelay } from '../utils/checkout'

// Return page after Paystack's hosted checkout (guest purchases). The
// `reference` in the URL is only a lookup key: the server shows this order
// only to the browser that started it (HttpOnly checkout cookie) and only
// reports success after verifying the payment with Paystack itself.
export default function CheckoutCompletePage() {
  const [params] = useSearchParams()
  const reference = params.get('reference') || params.get('trxref')
  const [status, setStatus] = useState(reference ? undefined : null)
  const [settings, setSettings] = useState(null)
  const [downloading, setDownloading] = useState(false)
  const [downloadError, setDownloadError] = useState(null)
  const attempts = useRef(0)

  useSeo({ title: 'Your order | Women Shaping Futures', robots: 'noindex, nofollow' })
  useNoReferrer()

  const load = useCallback(async () => {
    try {
      const data = await fetchGuestPayment(reference)
      setStatus(data)
      return data
    } catch (err) {
      setStatus(err?.response?.status === 404 ? null : { state: 'unknown' })
      return null
    }
  }, [reference])

  useEffect(() => {
    if (!reference) return undefined
    let timer
    let active = true
    fetchCheckoutSettings().then((s) => active && setSettings(s)).catch(() => {})
    async function tick() {
      const data = await load()
      if (!active) return
      const presentation = checkoutStatePresentation(data?.state)
      if (data && !presentation.final) {
        const delay = nextPollDelay(attempts.current++)
        if (delay) timer = setTimeout(tick, delay)
      }
      if (data?.state === 'paid') trackEvent('guest_checkout_paid', { resourceSlug: data.productSlug })
    }
    tick()
    return () => { active = false; clearTimeout(timer) }
  }, [reference, load])

  async function download() {
    setDownloading(true)
    setDownloadError(null)
    try {
      const url = await guestDownload(reference)
      window.location.assign(url)
    } catch {
      setDownloadError('We couldn\'t start the download. Please try again, or use the link in your email.')
    } finally {
      setDownloading(false)
    }
  }

  if (status === undefined) return <PageLoader />

  if (status === null) {
    return (
      <div className="container-editorial max-w-2xl py-14">
        <h1 className="font-serif text-3xl font-semibold text-charcoal">We can&apos;t show this order here</h1>
        <p className="mt-4 text-charcoal-600">
          For your security, an order is only shown in the browser it was placed in. If you completed a payment, your
          receipt and download link are on their way to your email.
        </p>
        <p className="mt-4">
          <Link to="/recover-purchases" className="font-semibold text-burgundy-600 hover:underline">Get a new access link by email</Link>
        </p>
      </div>
    )
  }

  const presentation = checkoutStatePresentation(status.state)
  const order = status.order
  const Icon = presentation.tone === 'success' ? CheckCircle2 : presentation.tone === 'pending' ? Clock : XCircle

  return (
    <div className="container-editorial max-w-2xl py-14">
      <div aria-live="polite">
        <Icon size={36} aria-hidden="true" className={presentation.tone === 'success' ? 'text-emerald-700' : presentation.tone === 'error' ? 'text-burgundy-600' : 'text-charcoal-600'} />
        <h1 className="mt-3 font-serif text-3xl font-semibold text-charcoal">
          {status.state === 'paid' ? (settings?.confirmationHeading || presentation.title) : presentation.title}
        </h1>
        {presentation.message && <p className="mt-3 text-charcoal-600">{presentation.message}</p>}
      </div>

      {status.state === 'paid' && order && (
        <>
          {settings?.confirmationMessage && <p className="mt-3 text-charcoal-600">{settings.confirmationMessage}</p>}
          <dl className="mt-6 grid grid-cols-1 gap-3 border border-taupe-200 bg-white p-5 text-sm sm:grid-cols-2">
            <div><dt className="text-charcoal-600">Order number</dt><dd className="font-semibold text-charcoal">{order.orderNumber}</dd></div>
            <div><dt className="text-charcoal-600">Product</dt><dd className="font-semibold text-charcoal">{order.productName}</dd></div>
            <div><dt className="text-charcoal-600">Amount paid</dt><dd className="font-semibold text-charcoal">{order.amountLabel}</dd></div>
            <div><dt className="text-charcoal-600">Payment</dt><dd className="font-semibold text-emerald-800">Confirmed</dd></div>
          </dl>
          {status.programs?.length > 0 && (
            <div className="mt-4 text-sm text-charcoal-600">
              <p className="font-semibold text-charcoal">Courses included</p>
              <ul className="mt-1 list-disc pl-5">{status.programs.map((c) => <li key={c.slug}>{c.title}</li>)}</ul>
            </div>
          )}
          {order.activationRequired ? (
            <div className="mt-6 border border-taupe-200 bg-cream p-5 text-sm text-charcoal">
              <p className="font-semibold">Next: activate your course</p>
              <ol className="mt-2 list-decimal space-y-1 pl-5 text-charcoal-600">
                <li>Open the activation link we&apos;ve just emailed you.</li>
                <li>Sign in, or create a free account <strong>with the same email address</strong> you paid with, and confirm that email.</li>
                <li>Choose &quot;Add to my account&quot; — your course appears in My learning.</li>
              </ol>
              <div className="mt-4 flex flex-wrap gap-3">
                <Link to="/login" className="btn-secondary !py-2">Sign in</Link>
                <Link to="/register" className="btn-secondary !py-2">Create a free account</Link>
              </div>
            </div>
          ) : (
          <button type="button" onClick={download} disabled={downloading || !order.downloadAvailable} className="btn-primary mt-6 disabled:opacity-60">
            <Download size={16} /> {downloading ? 'Preparing your download…' : 'Download now'}
          </button>
          )}
          {downloadError && <p role="alert" className="mt-2 text-sm text-burgundy-700">{downloadError}</p>}
          <p className="mt-4 text-sm text-charcoal-600">
            {order.activationRequired ? 'Your receipt is in the same email.' : (settings?.downloadInstructions || 'We\'ve also emailed your receipt and a personal link so you can download again later.')}
            {order.emailStatus === 'failed' && ' If the email doesn\'t arrive, request a new link on the purchase recovery page.'}
          </p>
          <p className="mt-2 text-sm">
            <Link to="/recover-purchases" className="font-semibold text-burgundy-600 hover:underline">Lost your link? Recover your purchases</Link>
          </p>
          {!order.activationRequired && <div className="mt-8 border-t border-taupe-200 pt-6">
            <p className="text-sm text-charcoal">{settings?.accountInvitation}</p>
            <Link to="/register" className="btn-secondary mt-3 inline-flex">Create a free account</Link>
            <p className="mt-2 text-xs text-charcoal-600/80">Optional. Then open the link in your email and choose &quot;Add to my account&quot;.</p>
          </div>}
        </>
      )}

      {['failed', 'cancelled'].includes(status.state) && status.productSlug && (
        <Link to={`/checkout/resources/${status.productSlug}`} className="btn-primary mt-6 inline-flex">Try again</Link>
      )}

      {settings?.supportEmail && (
        <p className="mt-8 text-xs text-charcoal-600/80">
          Need help? Contact <a href={`mailto:${settings.supportEmail}`} className="font-semibold text-burgundy-600 hover:underline">{settings.supportEmail}</a>
          {order?.orderNumber ? ` and mention order ${order.orderNumber}.` : '.'}
        </p>
      )}
    </div>
  )
}
