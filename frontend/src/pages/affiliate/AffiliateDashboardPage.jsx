// Batch D6a: the affiliate's own dashboard (Account → Affiliate). Every
// figure is the affiliate's own record from the affiliate API, which never
// returns buyer identities, other affiliates or partner/WSF finance data.
// Empty states say so; nothing is filled with example figures.
import { useEffect, useState } from 'react'
import { toast } from 'react-toastify'
import { Copy } from 'lucide-react'
import PageLoader from '../../components/ui/PageLoader'
import useSeo from '../../hooks/useSeo'
import { formatDate } from '../../utils/format'
import { errorMessage } from '../../api/adminPartners'
import {
  applyAsAffiliate, fetchAffiliateBalances, fetchAffiliateConversions, fetchAffiliateMe, fetchAffiliatePayments, makeReferralLink,
} from '../../api/affiliates'

const KINDS = [
  ['creator', 'Professional creator'], ['coach', 'Career coach'], ['trainer', 'Trainer'],
  ['community_leader', 'Community leader'], ['organization', 'Organization'], ['partner', 'Approved partner'],
]
const STATE_LABELS = { pending: 'Pending (holding period)', approved: 'Approved', held: 'Under review', reversed: 'Reversed' }
const STATUS_LABELS = { applied: 'Application received', approved: 'Approved', suspended: 'Suspended', terminated: 'Ended', rejected: 'Not approved' }

function Panel({ title, children, ...rest }) {
  return (
    <section className="border border-taupe-200 bg-white p-5" {...rest}>
      {title && <h3 className="mb-3 font-serif text-lg font-semibold text-charcoal">{title}</h3>}
      {children}
    </section>
  )
}

function ApplyForm({ onDone }) {
  const [form, setForm] = useState({ displayName: '', kind: 'coach', applicationNote: '', websiteUrl: '' })
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }))
  async function submit(event) {
    event.preventDefault()
    setBusy(true)
    try {
      await applyAsAffiliate({ ...form, websiteUrl: form.websiteUrl.trim() || undefined })
      toast.success('Application sent.')
      onDone()
    } catch (err) {
      toast.error(errorMessage(err, "Couldn't send the application."))
    } finally {
      setBusy(false)
    }
  }
  return (
    <Panel title="Apply to refer people to WSF">
      <p className="mb-4 text-sm text-charcoal-600">
        WSF staff review every application. Approval doesn’t make you a learning partner or give you any other access.
        Commission terms are set in a written agreement before any referral counts.
      </p>
      <form onSubmit={submit} className="grid gap-3 text-sm" data-testid="affiliate-apply">
        <label>Public name<input required value={form.displayName} onChange={set('displayName')} className="mt-1 w-full border border-taupe-300 px-3 py-2" /></label>
        <label>Type
          <select value={form.kind} onChange={set('kind')} className="mt-1 w-full border border-taupe-300 px-3 py-2">
            {KINDS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
        </label>
        <label>How would you refer people?<textarea required rows={4} value={form.applicationNote} onChange={set('applicationNote')} className="mt-1 w-full border border-taupe-300 px-3 py-2" /></label>
        <label>Website (optional, https://)<input value={form.websiteUrl} onChange={set('websiteUrl')} className="mt-1 w-full border border-taupe-300 px-3 py-2" /></label>
        <button type="submit" disabled={busy} className="btn-primary justify-self-start disabled:opacity-60">{busy ? 'Sending…' : 'Send application'}</button>
      </form>
    </Panel>
  )
}

function LinkBuilder({ codes, items }) {
  const active = codes.filter((c) => c.status === 'active')
  const [code, setCode] = useState(active[0]?.code || '')
  const [target, setTarget] = useState('section:home')
  const [url, setUrl] = useState('')
  if (!active.length) return <p className="text-sm text-charcoal-600">You have no active referral code yet. WSF staff issue codes.</p>
  async function build() {
    const [kind, value] = target.split(':')
    const body = kind === 'section' ? { code, section: value } : { code, type: kind, id: Number(value) }
    try {
      setUrl((await makeReferralLink(body)).url)
    } catch (err) {
      toast.error(errorMessage(err, "Couldn't make that link."))
    }
  }
  return (
    <div className="grid gap-3 text-sm">
      <div className="flex flex-wrap gap-2">
        <select aria-label="Code" value={code} onChange={(e) => setCode(e.target.value)} className="border border-taupe-300 px-3 py-2">
          {active.map((c) => <option key={c.id} value={c.code}>{c.code}</option>)}
        </select>
        <select aria-label="Page" value={target} onChange={(e) => setTarget(e.target.value)} className="flex-1 border border-taupe-300 px-3 py-2">
          <option value="section:home">Home page</option>
          <option value="section:learning">Learning</option>
          <option value="section:resources">Resources</option>
          <option value="section:shop">Shop</option>
          {items.map((i) => <option key={`${i.type}:${i.id}`} value={`${i.type}:${i.id}`}>{i.title}</option>)}
        </select>
        <button type="button" onClick={build} className="btn-secondary !py-2">Make link</button>
      </div>
      {url && (
        <p className="flex flex-wrap items-center gap-2 break-all" data-testid="affiliate-link">
          <code className="bg-cream-50 px-2 py-1">{url}</code>
          <button type="button" onClick={() => navigator.clipboard?.writeText(url).then(() => toast.success('Copied.'))} className="inline-flex items-center gap-1 text-xs font-semibold text-burgundy-600"><Copy size={14} /> Copy</button>
        </p>
      )}
    </div>
  )
}

function Money({ balances }) {
  if (!balances) return <PageLoader />
  return (
    <div className="grid gap-4 md:grid-cols-2">
      {balances.map((b) => (
        <dl key={b.currency} className="grid grid-cols-2 gap-1 border border-taupe-200 p-3 text-sm" data-testid={`affiliate-balance-${b.currency}`}>
          <dt className="col-span-2 font-semibold">{b.currency}</dt>
          <dt>Verified conversions</dt><dd className="text-right">{b.recordCount}</dd>
          <dt>Commission (after refunds)</dt><dd className="text-right">{b.earnedFormatted}</dd>
          <dt>Paid</dt><dd className="text-right">{b.settledFormatted}</dd>
          <dt>Unpaid</dt><dd className="text-right">{b.outstandingFormatted}</dd>
          <dt>Pending (holding period or review)</dt><dd className="text-right">{b.heldFormatted}</dd>
          <dt className="font-semibold">Ready to be paid</dt><dd className="text-right font-semibold">{b.payableNowFormatted}</dd>
        </dl>
      ))}
    </div>
  )
}

export default function AffiliateDashboardPage() {
  useSeo({ title: 'Affiliate | Women Shaping Futures', robots: 'noindex, nofollow' })
  const [me, setMe] = useState(undefined)
  const [balances, setBalances] = useState(null)
  const [conversions, setConversions] = useState([])
  const [payments, setPayments] = useState([])
  const [reload, setReload] = useState(0)

  useEffect(() => {
    let live = true
    fetchAffiliateMe().then((data) => {
      if (!live) return
      setMe(data)
      if (data?.affiliate && data.affiliate.status !== 'applied' && data.affiliate.status !== 'rejected') {
        fetchAffiliateBalances().then((b) => live && setBalances(b)).catch(() => {})
        fetchAffiliateConversions().then((c) => live && setConversions(c || [])).catch(() => {})
        fetchAffiliatePayments().then((p) => live && setPayments(p || [])).catch(() => {})
      }
    }).catch(() => live && setMe(null))
    return () => { live = false }
  }, [reload])

  if (me === undefined) return <PageLoader />
  if (me === null) return <p className="text-sm text-burgundy-700">Couldn’t load your affiliate account.</p>
  const affiliate = me.affiliate
  if (!affiliate) {
    return me.programOpen ? <ApplyForm onDone={() => setReload((n) => n + 1)} />
      : <Panel title="Affiliate programme"><p className="text-sm text-charcoal-600">The affiliate programme isn’t open.</p></Panel>
  }
  const approved = !['applied', 'rejected'].includes(affiliate.status)

  return (
    <div className="space-y-5" data-testid="affiliate-dashboard">
      <Panel title={affiliate.displayName}>
        <p className="text-sm">Status: <strong>{STATUS_LABELS[affiliate.status] || affiliate.status}</strong>
          {affiliate.statusReason && affiliate.status !== 'approved' ? ` — ${affiliate.statusReason}` : ''}</p>
        {!approved && <p className="mt-2 text-sm text-charcoal-600">We’ll email you when your application has been reviewed.</p>}
      </Panel>
      {approved && (
        <>
          <Panel title="Your agreement">
            {me.agreement ? (
              <dl className="grid grid-cols-2 gap-1 text-sm">
                <dt>Agreement</dt><dd>{me.agreement.reference}</dd>
                <dt>Commission</dt>
                <dd>{me.agreement.commissionPercent ? `${me.agreement.commissionPercent}% of the amount the buyer paid, after any discount`
                  : Object.values(me.agreement.commissionFixed).map((m) => m.formatted).join(' / ') + ' per eligible purchase'}</dd>
                <dt>Currencies</dt><dd>{me.agreement.currencies.join(', ')}</dd>
                <dt>Referral period</dt><dd>{me.agreement.attributionDays} days after someone follows your link</dd>
                <dt>Holding period</dt><dd>{me.agreement.holdingDays} days after payment</dd>
                <dt>Minimum payment</dt><dd>{Object.values(me.agreement.minimumPayout).map((m) => m.formatted).join(' / ') || 'None agreed'}</dd>
                {me.agreement.payoutTerms && (<><dt>Payment terms</dt><dd>{me.agreement.payoutTerms}</dd></>)}
                <dt>Recurring commission</dt><dd>No</dd>
              </dl>
            ) : <p className="text-sm text-charcoal-600">No agreement is active, so referrals don’t count right now.</p>}
            <p className="mt-3 text-xs text-charcoal-600">
              A referral never changes the buyer’s price. Only verified payments under an active agreement count; refunds and
              chargebacks reduce commission in proportion.
            </p>
          </Panel>
          <Panel title="Disclosure">
            {me.disclosure
              ? <p className="text-sm">{me.disclosure}</p>
              : <p className="text-sm text-charcoal-600">WSF hasn’t published disclosure wording yet.</p>}
            <p className="mt-2 text-xs text-charcoal-600">Tell your audience clearly that you may earn a commission when they buy through your link.</p>
          </Panel>
          <Panel title="Referral links">
            <LinkBuilder codes={me.codes} items={me.eligibleItems} />
          </Panel>
          <Panel title="Earnings"><Money balances={balances} /></Panel>
          <Panel title="Verified conversions">
            {conversions.length === 0 ? <p className="text-sm text-charcoal-600">No verified purchases through your links yet.</p> : (
              <table className="w-full text-left text-sm">
                <thead><tr><th>Date</th><th>Item</th><th>Paid</th><th>Commission</th><th>Now</th><th>Status</th></tr></thead>
                <tbody>
                  {conversions.map((c) => (
                    <tr key={c.id} className="border-t border-taupe-100">
                      <td>{formatDate(c.recognizedAt)}</td><td>{c.item.title}</td><td>{c.amountPaid.formatted}</td>
                      <td>{c.commission.formatted}</td><td>{c.currentCommission.formatted}</td><td>{STATE_LABELS[c.state] || c.state}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Panel>
          <Panel title="Payments">
            {payments.length === 0 ? <p className="text-sm text-charcoal-600">No payments yet. WSF pays commission manually and records each payment here.</p> : (
              <ul className="space-y-1 text-sm">
                {payments.map((p) => (
                  <li key={p.id}>{p.amount.formatted} · {p.kind === 'recovery' ? 'recovered by WSF' : 'paid'} · {formatDate(p.paidOn)} · ref {p.externalReference}</li>
                ))}
              </ul>
            )}
          </Panel>
        </>
      )}
    </div>
  )
}
