import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { useSelector } from 'react-redux'
import { Download } from 'lucide-react'
import { accessDownload, claimPurchases, fetchPurchaseAccess } from '../api/checkout'
import PageLoader from '../components/ui/PageLoader'
import useSeo from '../hooks/useSeo'
import useNoReferrer from '../hooks/useNoReferrer'
import { formatDate } from '../utils/format'
import { takeCapturedSecret } from '../utils/sensitivePaths'

// Opened from a purchase confirmation or recovery email. The token proves
// the email was received; it never signs anyone in. "Add to my account"
// needs both this token and a signed-in account with a verified email.
export default function PurchaseAccessPage() {
  // From the URL fragment, captured and removed from the address bar before
  // the app rendered (utils/sensitivePaths.js).
  const [token] = useState(() => takeCapturedSecret())
  const signedIn = Boolean(useSelector((s) => s.auth?.accessToken))
  const [data, setData] = useState(token ? undefined : null)
  const [busy, setBusy] = useState(null)
  const [message, setMessage] = useState(null)

  useSeo({ title: 'Your purchases | Women Shaping Futures', robots: 'noindex, nofollow' })
  useNoReferrer()

  useEffect(() => {
    if (!token) return undefined
    let active = true
    fetchPurchaseAccess(token).then((d) => active && setData(d)).catch(() => active && setData(null))
    return () => { active = false }
  }, [token])

  async function download(orderNumber) {
    setBusy(orderNumber)
    setMessage(null)
    try {
      window.location.assign(await accessDownload(token, orderNumber))
    } catch {
      setMessage({ tone: 'error', text: 'We couldn\'t start the download. The link may have expired — request a new one below.' })
    } finally {
      setBusy(null)
    }
  }

  async function claim() {
    setBusy('claim')
    setMessage(null)
    try {
      const result = await claimPurchases(token)
      const parts = []
      if (result.claimed.length) parts.push(`Added to your account: ${result.claimed.join(', ')}. Courses are now in My learning.`)
      if (result.alreadyOwned.length) parts.push(`Already in your account, so left as is: ${result.alreadyOwned.join(', ')}.`)
      setMessage({ tone: 'success', text: parts.join(' ') || 'Nothing new to add.' })
      // Claiming revokes this emailed link (the account now manages them), so
      // update the list in place rather than re-reading it with the link.
      setData((d) => ({ ...d, purchases: d.purchases.filter((x) => !result.claimed.includes(x.orderNumber)) }))
    } catch (err) {
      setMessage({ tone: 'error', text: err?.response?.data?.error?.message || 'We couldn\'t add these purchases right now.' })
    } finally {
      setBusy(null)
    }
  }

  if (data === undefined) return <PageLoader />

  if (data === null) {
    return (
      <div className="container-editorial max-w-2xl py-14">
        <h1 className="font-serif text-3xl font-semibold text-charcoal">This link has expired</h1>
        <p className="mt-4 text-charcoal-600">Your purchases are still yours. Request a fresh access link with the email you used to buy.</p>
        <Link to="/recover-purchases" className="btn-primary mt-6 inline-flex">Get a new link</Link>
      </div>
    )
  }

  return (
    <div className="container-editorial max-w-3xl py-14">
      <h1 className="font-serif text-3xl font-semibold text-charcoal">Your purchases</h1>
      <p className="mt-3 text-sm text-charcoal-600">This page is personal — please don&apos;t share its address. The link works until {formatDate(data.expiresAt)}.</p>
      {message && (
        <p role={message.tone === 'error' ? 'alert' : 'status'} className={`mt-4 text-sm ${message.tone === 'error' ? 'text-burgundy-700' : 'text-emerald-800'}`}>{message.text}</p>
      )}
      {data.purchases.length === 0 ? (
        <p className="mt-8 text-charcoal-600">
          There are no purchases to show for this link. Purchases added to an account appear under{' '}
          <Link to="/account/purchases" className="font-semibold text-burgundy-600 hover:underline">My purchases</Link>
          {' '}(courses also in <Link to="/account/learning" className="font-semibold text-burgundy-600 hover:underline">My learning</Link>).
        </p>
      ) : (
        <ul className="mt-8 divide-y divide-taupe-200 border border-taupe-200 bg-white">
          {data.purchases.map((p) => (
            <li key={p.orderNumber} className="flex flex-col gap-3 p-5 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex gap-4">
                {p.coverUrl && <img src={p.coverUrl} alt="" className="h-16 w-12 object-cover" />}
                <div>
                  <p className="font-semibold text-charcoal">{p.productName}</p>
                  {p.kind === 'bundle' && p.programs?.length > 0 && <p className="text-xs text-charcoal-600">Includes: {p.programs.map((c) => c.title).join(', ')}</p>}
                  <p className="text-xs text-charcoal-600">Order {p.orderNumber} · {formatDate(p.purchasedAt)} · {p.amountLabel}</p>
                </div>
              </div>
              {p.kind === 'course' || p.kind === 'bundle' ? (
                signedIn
                  ? <button type="button" onClick={claim} disabled={busy === 'claim'} className="btn-primary !py-2 disabled:opacity-60">{busy === 'claim' ? 'Activating…' : p.kind === 'bundle' ? 'Activate courses' : 'Activate course'}</button>
                  : <Link to="/login" state={{ from: '/purchases/access' }} className="btn-primary !py-2">Sign in to activate</Link>
              ) : (
              <button type="button" onClick={() => download(p.orderNumber)} disabled={busy === p.orderNumber} className="btn-primary !py-2 disabled:opacity-60">
                <Download size={15} /> {busy === p.orderNumber ? 'Preparing…' : 'Download'}
              </button>
              )}
            </li>
          ))}
        </ul>
      )}
      {data.purchases.length > 0 && (
        <div className="mt-8 border-t border-taupe-200 pt-6 text-sm text-charcoal-600">
          {signedIn ? (
            <>
              <p>Keep these with the rest of your Women Shaping Futures account.</p>
              <button type="button" onClick={claim} disabled={busy === 'claim'} className="btn-secondary mt-3 disabled:opacity-60">
                {busy === 'claim' ? 'Adding…' : 'Add to my account'}
              </button>
            </>
          ) : (
            <p>
              {data.purchases.some((x) => x.kind === 'course' || x.kind === 'bundle') && 'Courses need a free account (for your progress and certificate). Use the same email address you paid with. '}
              Want to keep all your purchases in one place?{' '}
              <Link to="/login" state={{ from: '/purchases/access' }} className="font-semibold text-burgundy-600 hover:underline">Sign in</Link>{' '}
              or <Link to="/register" className="font-semibold text-burgundy-600 hover:underline">create a free account</Link>, then come back to this page.
            </p>
          )}
        </div>
      )}
    </div>
  )
}
