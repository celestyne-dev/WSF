import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Download } from 'lucide-react'
import { fetchMyPurchases, myPurchaseDownload } from '../api/checkout'
import EmptyState from '../components/ui/EmptyState'
import PageLoader from '../components/ui/PageLoader'
import useSeo from '../hooks/useSeo'
import { formatDate } from '../utils/format'

const STATUS_LABELS = { active: 'Paid', refunded: 'Refunded', revoked: 'Access revoked' }

// Account > My purchases: every purchase linked to this account (bought
// while signed in, or a guest purchase the member added with its emailed link).
export default function AccountPurchasesPage() {
  const [items, setItems] = useState(undefined)
  const [busy, setBusy] = useState(null)
  const [error, setError] = useState(null)
  useSeo({ title: 'My purchases | Women Shaping Futures', robots: 'noindex, nofollow' })

  useEffect(() => {
    let active = true
    fetchMyPurchases().then((d) => active && setItems(d)).catch(() => active && setItems([]))
    return () => { active = false }
  }, [])

  async function download(orderNumber) {
    setBusy(orderNumber)
    setError(null)
    try {
      window.location.assign(await myPurchaseDownload(orderNumber))
    } catch {
      setError('We couldn\'t start the download. Please try again.')
    } finally {
      setBusy(null)
    }
  }

  if (items === undefined) return <PageLoader />
  return (
    <div>
      <h1 className="font-serif text-2xl font-semibold text-charcoal">My purchases</h1>
      <p className="mt-1 text-sm text-charcoal-600">
        Bought something without signing in? Open the link in your purchase email and choose &quot;Add to my account&quot;,
        or <Link to="/recover-purchases" className="font-semibold text-burgundy-600 hover:underline">request a new link</Link>.
      </p>
      {error && <p role="alert" className="mt-3 text-sm text-burgundy-700">{error}</p>}
      {items.length === 0 ? (
        <EmptyState title="No purchases yet" description="eBooks, workbooks, courses and other purchases appear here." />
      ) : (
        <ul className="mt-6 divide-y divide-taupe-200 border border-taupe-200 bg-white">
          {items.map((p) => (
            <li key={p.orderNumber || p.productSlug} className="flex flex-col gap-3 p-5 sm:flex-row sm:items-center sm:justify-between">
              <div className="flex gap-4">
                {p.coverUrl && <img src={p.coverUrl} alt="" className="h-16 w-12 object-cover" />}
                <div>
                  <Link to={p.kind === 'bundle' ? `/shop/${p.productSlug}` : p.courseUrl || `/resources/${p.productSlug}`} className="font-semibold text-charcoal hover:text-burgundy-600">{p.productName}</Link>
                  <p className="text-xs text-charcoal-600">
                    {[p.orderNumber && `Order ${p.orderNumber}`, formatDate(p.purchasedAt), p.amountLabel, STATUS_LABELS[p.status] || p.status]
                      .filter(Boolean).join(' · ')}
                  </p>
                  {p.kind === 'bundle' && p.programs?.length > 0 && (
                    <ul className="mt-1 text-xs text-charcoal-600">
                      {p.programs.map((c) => <li key={c.slug || c.title}>{c.slug && p.status === 'active' ? <Link to={`/learning/${c.slug}`} className="hover:underline">{c.title}</Link> : c.title}</li>)}
                    </ul>
                  )}
                </div>
              </div>
              {p.status === 'active' && p.kind === 'bundle' && (
                <Link to="/account/learning" className="btn-primary !py-2">Open My Learning</Link>
              )}
              {p.status === 'active' && p.kind === 'course' && (
                <Link to={p.courseUrl} className="btn-primary !py-2">Open course</Link>
              )}
              {p.status === 'active' && p.kind !== 'course' && p.kind !== 'bundle' && p.orderNumber && (
                <button type="button" onClick={() => download(p.orderNumber)} disabled={busy === p.orderNumber} className="btn-primary !py-2 disabled:opacity-60">
                  <Download size={15} /> {busy === p.orderNumber ? 'Preparing…' : 'Download'}
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
