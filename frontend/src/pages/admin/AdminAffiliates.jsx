// Batch D6a: Studio → Learning partners → Affiliates. Onboarding, versioned
// agreements (drafted by partners.manage, activated by a financial
// approver), codes, conversion review and the approved disclosure text.
// Payouts, manual adjustments and statements are in Finance (party type
// "affiliate"). Nothing here moves money.
import { useEffect, useState } from 'react'
import { useSelector } from 'react-redux'
import { toast } from 'react-toastify'
import TargetPicker from '../../components/commerce/TargetPicker'
import { hasPermission } from '../../utils/permissions'
import { formatDate } from '../../utils/format'
import { errorMessage } from '../../api/adminPartners'
import { CURRENCIES, agreementFormToPayload, agreementToForm } from '../../utils/affiliateForm'
import { bpsToPercent } from '../../utils/commerceInput'
import {
  activateAffiliateAgreement, changeAffiliateStatus, createAffiliate, createAffiliateAgreement, createAffiliateCode,
  endAffiliateAgreement, fetchAffiliate, fetchAffiliateConversionsAdmin, fetchAffiliateReport, fetchAffiliateSettings,
  fetchAffiliates, retireAffiliateCode, reviewAffiliateConversion, saveAffiliateSettings, updateAffiliate,
  updateAffiliateAgreement,
} from '../../api/affiliates'

const field = 'border border-taupe-300 px-3 py-2 text-sm focus:border-burgundy-500 focus:outline-none'
const NEXT = { applied: ['approved', 'rejected'], approved: ['suspended', 'terminated'], suspended: ['approved', 'terminated'] }
const FLAG_LABELS = {
  affiliate_not_active: 'Affiliate not active at payment', possible_self_referral: 'Buyer email resembles the affiliate’s',
  repeat_buyer: 'Same buyer again within 24 hours', high_volume: 'Unusual number in one hour',
  commission_capped: 'Commission capped at the available revenue',
}

function Section({ title, children }) {
  return (
    <section className="border border-taupe-200 bg-white p-5">
      <h2 className="mb-3 font-serif text-lg font-semibold">{title}</h2>
      {children}
    </section>
  )
}

function AgreementEditor({ affiliateId, agreement, onSaved }) {
  const [form, setForm] = useState(() => agreementToForm(agreement))
  const [errors, setErrors] = useState({})
  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }))
  async function save() {
    const { body, errors: problems } = agreementFormToPayload(form)
    setErrors(problems || {})
    if (problems) return
    try {
      if (agreement) await updateAffiliateAgreement(agreement.id, body)
      else await createAffiliateAgreement(affiliateId, body)
      toast.success('Draft saved.')
      onSaved()
    } catch (err) {
      toast.error(errorMessage(err, "Couldn't save the draft."))
    }
  }
  const input = (k, label, props = {}) => (
    <label className="block text-xs">{label}
      <input className={`${field} mt-1 w-full`} value={form[k]} onChange={(e) => set(k, e.target.value)} {...props} />
      {errors[k] && <span className="text-burgundy-700">{errors[k]}</span>}
    </label>
  )
  return (
    <div className="grid gap-3 border border-taupe-200 p-3 md:grid-cols-2" data-testid="affiliate-agreement-editor">
      <p className="text-xs text-charcoal-600 md:col-span-2">Enter terms exactly as in the signed agreement. Blank fields are not defaulted.</p>
      <label className="block text-xs">Commission type
        <select className={`${field} mt-1 w-full`} value={form.commissionKind} onChange={(e) => set('commissionKind', e.target.value)}>
          <option value="percentage">Percentage of the amount paid</option><option value="fixed">Fixed amount per purchase</option>
        </select>
      </label>
      {form.commissionKind === 'percentage' ? input('commissionPercent', 'Commission %') : (
        <div className="grid grid-cols-2 gap-2">{input('fixedKES', 'Fixed KES')}{input('fixedUSD', 'Fixed USD')}</div>
      )}
      {errors.commissionFixed && <p className="text-xs text-burgundy-700">{errors.commissionFixed}</p>}
      <fieldset className="text-xs"><legend>Currencies</legend>
        {CURRENCIES.map((c) => (
          <label key={c} className="mr-3"><input type="checkbox" checked={form.currencies.includes(c)}
            onChange={(e) => set('currencies', e.target.checked ? [...form.currencies, c] : form.currencies.filter((x) => x !== c))} /> {c}</label>
        ))}
      </fieldset>
      <label className="block text-xs">Eligible items
        <select className={`${field} mt-1 w-full`} value={form.scope} onChange={(e) => set('scope', e.target.value)}>
          <option value="selected">Selected items</option><option value="all">Every eligible WSF item</option>
        </select>
      </label>
      {form.scope === 'selected' && <div className="md:col-span-2"><TargetPicker targets={form.targets} onChange={(t) => set('targets', t)} /></div>}
      <label className="text-xs md:col-span-2"><input type="checkbox" checked={form.partnerCoursesEligible} onChange={(e) => set('partnerCoursesEligible', e.target.checked)} />{' '}
        Partner courses may count (only where the partner’s own agreement also allows affiliates)</label>
      {input('attributionDays', 'Attribution period (days)')}
      {input('holdingDays', 'Holding period (days)')}
      {input('minimumKES', 'Minimum payout KES (blank = none agreed)')}
      {input('minimumUSD', 'Minimum payout USD (blank = none agreed)')}
      {input('effectiveFrom', 'Effective from', { type: 'date' })}
      {input('expiresOn', 'Expires on (optional)', { type: 'date' })}
      {input('termsDocumentReference', 'Signed agreement reference')}
      <label className="block text-xs md:col-span-2">Payout terms
        <textarea className={`${field} mt-1 w-full`} rows={2} value={form.payoutTerms} onChange={(e) => set('payoutTerms', e.target.value)} />
      </label>
      <p className="text-xs text-charcoal-600 md:col-span-2">Recurring commission isn’t available until the owner approves it.</p>
      <button type="button" className="btn-primary justify-self-start !py-2" onClick={save}>Save draft</button>
    </div>
  )
}

function Detail({ id, onChanged }) {
  const permissions = useSelector((s) => s.auth.user?.permissions)
  const canApprove = hasPermission({ permissions }, 'finance.approve')
  const canFinance = hasPermission({ permissions }, 'finance.manage')
  const [a, setA] = useState(null)
  const [editing, setEditing] = useState(null) // 'new' | agreement id
  const [reload, setReload] = useState(0)
  useEffect(() => {
    let live = true
    fetchAffiliate(id).then((d) => live && setA(d)).catch(() => {})
    return () => { live = false }
  }, [id, reload])
  if (!a) return <p className="text-sm">Loading…</p>
  const refresh = () => { setReload((n) => n + 1); onChanged() }
  async function run(fn, ok) {
    try { await fn(); toast.success(ok); refresh() } catch (err) { toast.error(errorMessage(err, "That didn't work.")) }
  }
  return (
    <div className="space-y-4" data-testid="affiliate-detail">
      <Section title={a.displayName}>
        <p className="text-sm">{a.email} · {a.kind} · <strong>{a.status}</strong>{a.statusReason ? ` — ${a.statusReason}` : ''}</p>
        {a.applicationNote && <p className="mt-2 text-sm text-charcoal-600">{a.applicationNote}</p>}
        <div className="mt-3 flex flex-wrap gap-2">
          {(NEXT[a.status] || []).map((to) => (
            <button key={to} type="button" className="btn-secondary !py-1.5 text-xs" onClick={() => {
              const reason = to === 'approved' ? null : window.prompt(`Reason (${to})`)
              if (to !== 'approved' && !reason) return
              run(() => changeAffiliateStatus(a.id, to, reason), `Now ${to}.`)
            }}>{to === 'approved' ? 'Approve' : to[0].toUpperCase() + to.slice(1)}</button>
          ))}
          {canFinance && (
            <label className="text-xs"><input type="checkbox" checked={a.payoutEligible}
              onChange={(e) => run(() => updateAffiliate(a.id, { payoutEligible: e.target.checked }), 'Saved.')} /> Payout-eligible</label>
          )}
        </div>
        <p className="mt-2 text-xs text-charcoal-600">Being an affiliate grants no partner, Studio or content rights.</p>
      </Section>
      <Section title="Agreements">
        <ul className="space-y-2 text-sm">
          {a.agreements.map((g) => (
            <li key={g.id} className="border-t border-taupe-100 pt-2">
              <strong>{g.reference}</strong> · {g.status} · {g.commissionKind === 'percentage' ? `${bpsToPercent(g.commissionBps)}%` : 'fixed'} ·{' '}
              {g.currencies.join('/')} · {g.attributionDays ?? '—'}d attribution · {g.holdingDays ?? '—'}d holding
              {g.problems.length > 0 && <p className="text-xs text-burgundy-700">{g.problems.join(' ')}</p>}
              <div className="mt-1 flex gap-2">
                {g.status === 'draft' && <button type="button" className="text-xs font-semibold text-burgundy-600" onClick={() => setEditing(g.id)}>Edit draft</button>}
                {g.status === 'draft' && canApprove && <button type="button" className="text-xs font-semibold text-burgundy-600"
                  onClick={() => window.confirm('Activate these commission terms? They are frozen once active.') && run(() => activateAffiliateAgreement(g.id), 'Activated.')}>Activate</button>}
                {g.status === 'active' && <button type="button" className="text-xs font-semibold text-burgundy-600" onClick={() => {
                  const reason = window.prompt('Reason for ending this agreement')
                  if (reason) run(() => endAffiliateAgreement(g.id, reason), 'Ended.')
                }}>End</button>}
              </div>
              {editing === g.id && <AgreementEditor affiliateId={a.id} agreement={g} onSaved={() => { setEditing(null); refresh() }} />}
            </li>
          ))}
        </ul>
        {editing === 'new'
          ? <AgreementEditor affiliateId={a.id} agreement={null} onSaved={() => { setEditing(null); refresh() }} />
          : a.status !== 'terminated' && a.status !== 'rejected' && <button type="button" className="btn-secondary mt-3 !py-1.5 text-xs" onClick={() => setEditing('new')}>New agreement version</button>}
      </Section>
      <Section title="Referral codes">
        <ul className="space-y-1 text-sm">
          {a.codes.map((c) => (
            <li key={c.id}><code>{c.code}</code> · {c.status} · visits (90 days): {a.visits?.[c.code] ?? 0}
              {c.status === 'active' && <button type="button" className="ml-2 text-xs font-semibold text-burgundy-600" onClick={() => run(() => retireAffiliateCode(c.id), 'Retired.')}>Retire</button>}
            </li>
          ))}
        </ul>
        {a.status === 'approved' && (
          <button type="button" className="btn-secondary mt-2 !py-1.5 text-xs" onClick={() => {
            const requested = window.prompt('Code (blank = random). Letters, digits and hyphens only; it is public.')
            if (requested !== null) run(() => createAffiliateCode(a.id, requested.trim() || null), 'Code created.')
          }}>Add code</button>
        )}
      </Section>
      <Section title="Balances">
        <ul className="text-sm">{a.balances.map((b) => (
          <li key={b.currency}>{b.currency}: earned {b.commissionEarnedFormatted}, pending {b.pendingFormatted}, under review {b.heldFormatted}, eligible {b.eligibleFormatted}, paid {b.paidFormatted}</li>
        ))}</ul>
        <p className="mt-1 text-xs text-charcoal-600">Payouts and adjustments: Finance → Payouts (party type “Affiliate”).</p>
      </Section>
    </div>
  )
}

function Conversions() {
  const [rows, setRows] = useState([])
  const [filter, setFilter] = useState('held')
  const [reload, setReload] = useState(0)
  useEffect(() => {
    let live = true
    fetchAffiliateConversionsAdmin(filter ? { review_status: filter } : {}).then((r) => live && setRows(r || [])).catch(() => {})
    return () => { live = false }
  }, [filter, reload])
  async function act(c, action) {
    const note = action === 'clear' ? window.prompt('Note (optional)') : window.prompt(`Note for ${action}`)
    if (action !== 'clear' && !note) return
    try {
      await reviewAffiliateConversion(c.id, action, note)
      toast.success('Saved.')
      setReload((n) => n + 1)
    } catch (err) {
      toast.error(errorMessage(err, "That didn't work."))
    }
  }
  return (
    <Section title="Conversions">
      <select className={field} value={filter} onChange={(e) => setFilter(e.target.value)} aria-label="Review filter">
        <option value="held">Held for review</option><option value="clear">Clear</option><option value="rejected">Rejected</option><option value="">All</option>
      </select>
      <p className="mt-2 text-xs text-charcoal-600">Signals only hold a conversion for a person to look at. Nothing is rejected automatically.</p>
      <table className="mt-2 w-full text-left text-sm">
        <thead><tr><th>Date</th><th>Payment</th><th>Item</th><th>Commission</th><th>Signals</th><th /></tr></thead>
        <tbody>
          {rows.map((c) => (
            <tr key={c.id} className="border-t border-taupe-100">
              <td>{formatDate(c.recognizedAt)}</td><td><code className="text-xs">{c.paymentReference}</code></td><td>{c.item.title}</td>
              <td>{c.commission.formatted} → {c.currentCommission.formatted}</td>
              <td className="text-xs">{(c.flags || []).map((f) => FLAG_LABELS[f] || f).join('; ')}</td>
              <td className="space-x-2 text-xs">
                {c.reviewStatus !== 'rejected' && <>
                  {c.reviewStatus === 'held' ? <button type="button" onClick={() => act(c, 'clear')}>Clear</button> : <button type="button" onClick={() => act(c, 'hold')}>Hold</button>}
                  <button type="button" onClick={() => act(c, 'reject')}>Reject</button>
                </>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {rows.length === 0 && <p className="mt-2 text-sm text-charcoal-600">Nothing here.</p>}
    </Section>
  )
}

function Settings() {
  const [text, setText] = useState('')
  useEffect(() => { fetchAffiliateSettings().then((s) => setText(s.disclosure || '')).catch(() => {}) }, [])
  return (
    <Section title="Approved disclosure text">
      <p className="mb-2 text-xs text-charcoal-600">Shown to visitors who arrive through a referral link and on affiliates’ dashboards. Use wording WSF has approved; nothing is added automatically.</p>
      <textarea className={`${field} w-full`} rows={3} value={text} onChange={(e) => setText(e.target.value)} aria-label="Disclosure text" />
      <button type="button" className="btn-secondary mt-2 !py-1.5 text-xs" onClick={() => saveAffiliateSettings(text).then(() => toast.success('Saved.')).catch((err) => toast.error(errorMessage(err)))}>Save</button>
    </Section>
  )
}

export default function AdminAffiliates() {
  const permissions = useSelector((s) => s.auth.user?.permissions)
  const canManage = hasPermission({ permissions }, 'partners.manage')
  const [rows, setRows] = useState([])
  const [report, setReport] = useState([])
  const [selected, setSelected] = useState(null)
  const [reload, setReload] = useState(0)
  const [form, setForm] = useState({ email: '', displayName: '', kind: 'coach' })
  useEffect(() => {
    let live = true
    if (canManage) fetchAffiliates().then((r) => live && setRows(r || [])).catch(() => {})
    fetchAffiliateReport().then((r) => live && setReport(r || [])).catch(() => {})
    return () => { live = false }
  }, [reload, canManage])

  async function create(event) {
    event.preventDefault()
    try {
      const a = await createAffiliate(form)
      setForm({ email: '', displayName: '', kind: 'coach' })
      setSelected(a.id)
      setReload((n) => n + 1)
    } catch (err) {
      toast.error(errorMessage(err, "Couldn't create the affiliate."))
    }
  }

  return (
    <div className="space-y-5" data-testid="admin-affiliates">
      <h1 className="font-serif text-2xl font-semibold">Affiliates</h1>
      <p className="text-sm text-charcoal-600">Referral attribution, commissions and payouts stay off until switched on in Commerce activation (affiliateProgram, affiliatePayouts).</p>
      {canManage && (
        <div className="grid gap-5 lg:grid-cols-[18rem_1fr]">
          <div className="space-y-3">
            <ul className="space-y-1 text-sm">
              {rows.map((a) => (
                <li key={a.id}><button type="button" className={`w-full text-left ${selected === a.id ? 'font-semibold text-burgundy-700' : ''}`} onClick={() => setSelected(a.id)}>
                  {a.displayName} <span className="text-xs text-charcoal-600">({a.status})</span></button></li>
              ))}
              {rows.length === 0 && <li className="text-charcoal-600">No affiliates yet.</li>}
            </ul>
            <form onSubmit={create} className="space-y-2 border border-taupe-200 p-3 text-xs">
              <p className="font-semibold">Add for an existing account</p>
              <input required placeholder="Account email" className={`${field} w-full`} value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
              <input required placeholder="Public name" className={`${field} w-full`} value={form.displayName} onChange={(e) => setForm({ ...form, displayName: e.target.value })} />
              <select className={`${field} w-full`} value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value })}>
                {['creator', 'coach', 'trainer', 'community_leader', 'organization', 'partner'].map((k) => <option key={k} value={k}>{k.replace('_', ' ')}</option>)}
              </select>
              <button type="submit" className="btn-secondary !py-1.5 text-xs">Add</button>
            </form>
          </div>
          <div>{selected ? <Detail id={selected} onChanged={() => setReload((n) => n + 1)} /> : <p className="text-sm text-charcoal-600">Choose an affiliate.</p>}</div>
        </div>
      )}
      <Conversions />
      <Section title="Report (by affiliate and currency)">
        {report.length === 0 ? <p className="text-sm text-charcoal-600">No conversions yet.</p> : (
          <table className="w-full text-left text-sm">
            <thead><tr><th>Affiliate</th><th>Currency</th><th>Conversions</th><th>Verified sales</th><th>Commission now</th><th>Eligible</th></tr></thead>
            <tbody>{report.map((r) => (
              <tr key={`${r.affiliateId}-${r.currency}`} className="border-t border-taupe-100">
                <td>{r.affiliate}</td><td>{r.currency}</td><td>{r.conversions}</td><td>{r.verifiedSales.formatted}</td>
                <td>{r.currentCommission.formatted}</td><td>{r.eligible.formatted}</td>
              </tr>
            ))}</tbody>
          </table>
        )}
      </Section>
      {canManage && <Settings />}
    </div>
  )
}
