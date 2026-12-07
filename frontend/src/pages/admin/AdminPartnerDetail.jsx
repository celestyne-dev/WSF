import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { toast } from 'react-toastify'
import {
  addPartnerMember, agreementAction, changePartnerStatus, createAgreement, deleteAgreement, errorMessage,
  fetchPartner, fetchPartnerBalances, removePartnerMember, updateAgreement, updatePartner, updatePartnerMember,
} from '../../api/adminPartners'
import { useSelector } from 'react-redux'
import { hasPermission } from '../../utils/permissions'
import { agreementBody, bpsToPercent, minorToInput, percentToBps } from '../../utils/commerceInput'
import { PARTNER_MODELS, PARTNER_STATUS_LABELS } from '../../constants/partners'

// Studio > Learning partners > one partner. Every commercial value on an
// agreement is entered by staff from the signed contract; this screen never
// suggests a split, fee, minimum or holding period (Batch D Part 3).
const field = 'w-full border border-taupe-300 bg-white px-3 py-2 text-sm'
const CURRENCIES = ['KES', 'USD']
const MEMBER_ROLES = [
  ['owner', 'Owner'], ['content_editor', 'Content editor'], ['finance_viewer', 'Finance viewer'],
  ['reporting_viewer', 'Reporting viewer'],
]
const LIABILITY = [['pro_rata', 'Shared pro rata'], ['wsf', 'WSF bears it first'], ['partner', 'Partner bears it first']]
const BEARERS = [['wsf', 'WSF'], ['partner', 'Partner'], ['shared', 'Shared by the split']]
const REASON_ACTIONS = new Set(['suspend', 'terminate'])
const AGREEMENT_ACTIONS = {
  draft: [['approve', 'Approve terms']],
  approved: [['activate', 'Activate'], ['new-version', 'Copy to new draft']],
  active: [['suspend', 'Suspend'], ['terminate', 'Terminate'], ['new-version', 'New version']],
  suspended: [['resume', 'Resume'], ['terminate', 'Terminate']],
}

function Section({ title, children, aside }) {
  return (
    <section className="space-y-3 border border-taupe-200 bg-white p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-serif text-xl text-charcoal">{title}</h2>
        {aside}
      </div>
      {children}
    </section>
  )
}

function Field({ label, children, hint }) {
  return (
    <label className="block text-sm">
      <span className="mb-1 block text-xs text-charcoal-600">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-charcoal-500">{hint}</span>}
    </label>
  )
}

function StatusBar({ partner, onChanged }) {
  const [target, setTarget] = useState('')
  const [reason, setReason] = useState('')
  async function apply() {
    try {
      await changePartnerStatus(partner.id, target, reason)
      toast.success('Status changed.')
      setTarget('')
      setReason('')
      onChanged()
    } catch (err) {
      toast.error(errorMessage(err))
    }
  }
  if (!partner.allowedTransitions.length) return null
  return (
    <div className="flex flex-wrap items-end gap-2">
      <Field label="Change status">
        <select className={field} value={target} onChange={(e) => setTarget(e.target.value)}>
          <option value="">Choose…</option>
          {partner.allowedTransitions.map((s) => <option key={s} value={s}>{PARTNER_STATUS_LABELS[s]}</option>)}
        </select>
      </Field>
      {target && (
        <Field label={['suspended', 'terminated', 'archived'].includes(target) ? 'Reason (required)' : 'Reason (optional)'}>
          <input className={field} value={reason} onChange={(e) => setReason(e.target.value)} />
        </Field>
      )}
      <button type="button" className="btn-secondary !py-2 text-sm" disabled={!target} onClick={apply}>Apply</button>
    </div>
  )
}

function ProfileForm({ partner, onSaved }) {
  const [form, setForm] = useState(() => ({
    partnershipModel: partner.partnershipModel, primaryContactName: partner.primaryContactName || '',
    primaryContactEmail: partner.primaryContactEmail || '', primaryContactPhone: partner.primaryContactPhone || '',
    businessEmail: partner.businessEmail || '', businessPhone: partner.businessPhone || '',
    businessAddress: partner.businessAddress || '', internalNotes: partner.internalNotes || '',
    currencies: partner.currencies, financiallyEligible: partner.financiallyEligible,
    payoutEligible: partner.payoutEligible,
  }))
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value }))
  const toggleCurrency = (c) => setForm((f) => ({
    ...f, currencies: f.currencies.includes(c) ? f.currencies.filter((x) => x !== c) : [...f.currencies, c],
  }))
  async function save(e) {
    e.preventDefault()
    setBusy(true)
    try {
      await updatePartner(partner.id, form, partner.updatedAt)
      toast.success('Partner saved.')
      onSaved()
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }
  return (
    <form onSubmit={save} className="grid gap-3 sm:grid-cols-2" aria-label="Partner profile">
      <Field label="Partnership model">
        <select className={field} value={form.partnershipModel} onChange={set('partnershipModel')}>
          {PARTNER_MODELS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
      </Field>
      <fieldset className="text-sm">
        <legend className="mb-1 text-xs text-charcoal-600">Currencies</legend>
        {CURRENCIES.map((c) => (
          <label key={c} className="mr-4 inline-flex items-center gap-1">
            <input type="checkbox" checked={form.currencies.includes(c)} onChange={() => toggleCurrency(c)} /> {c}
          </label>
        ))}
      </fieldset>
      <Field label="Primary contact"><input className={field} value={form.primaryContactName} onChange={set('primaryContactName')} /></Field>
      <Field label="Contact email"><input className={field} type="email" value={form.primaryContactEmail} onChange={set('primaryContactEmail')} /></Field>
      <Field label="Contact phone"><input className={field} value={form.primaryContactPhone} onChange={set('primaryContactPhone')} /></Field>
      <Field label="Business email"><input className={field} type="email" value={form.businessEmail} onChange={set('businessEmail')} /></Field>
      <Field label="Business phone"><input className={field} value={form.businessPhone} onChange={set('businessPhone')} /></Field>
      <Field label="Business address"><input className={field} value={form.businessAddress} onChange={set('businessAddress')} /></Field>
      <label className="inline-flex items-center gap-2 text-sm">
        <input type="checkbox" checked={form.financiallyEligible} onChange={set('financiallyEligible')} /> Financially eligible (onboarding checks done)
      </label>
      <label className="inline-flex items-center gap-2 text-sm">
        <input type="checkbox" checked={form.payoutEligible} onChange={set('payoutEligible')} /> Payout eligible (payment details verified outside WSF)
      </label>
      <div className="sm:col-span-2">
        <Field label="Internal notes (staff only)" hint="Do not record bank account numbers or passwords here.">
          <textarea className={field} rows={3} value={form.internalNotes} onChange={set('internalNotes')} />
        </Field>
      </div>
      <div className="sm:col-span-2"><button type="submit" className="btn-primary !py-2 text-sm" disabled={busy}>Save profile</button></div>
    </form>
  )
}

function Members({ partner, onChanged }) {
  const [email, setEmail] = useState('')
  const [role, setRole] = useState('content_editor')
  const run = async (fn, ok) => {
    try {
      await fn()
      toast.success(ok)
      onChanged()
    } catch (err) {
      toast.error(errorMessage(err))
    }
  }
  return (
    <div className="space-y-3">
      {partner.members.length === 0 && <p className="text-sm text-charcoal-600">No team members yet.</p>}
      <ul className="divide-y divide-taupe-200">
        {partner.members.map((m) => (
          <li key={m.id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
            <span>{m.name} <span className="text-charcoal-500">({m.email})</span></span>
            <span className="flex gap-2">
              <select aria-label={`Role for ${m.name}`} className="border border-taupe-300 px-2 py-1 text-sm" value={m.role}
                onChange={(e) => run(() => updatePartnerMember(partner.id, m.id, e.target.value), 'Role changed.')}>
                {MEMBER_ROLES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </select>
              <button type="button" className="text-sm text-burgundy-700 underline"
                onClick={() => window.confirm(`Remove ${m.name} from this partner?`) && run(() => removePartnerMember(partner.id, m.id), 'Member removed.')}>
                Remove
              </button>
            </span>
          </li>
        ))}
      </ul>
      <form className="flex flex-wrap items-end gap-2" aria-label="Add member"
        onSubmit={(e) => { e.preventDefault(); run(() => addPartnerMember(partner.id, email.trim(), role), 'Member added.').then(() => setEmail('')) }}>
        <Field label="Existing account email"><input className={field} type="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
        <Field label="Role">
          <select className={field} value={role} onChange={(e) => setRole(e.target.value)}>
            {MEMBER_ROLES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          </select>
        </Field>
        <button type="submit" className="btn-secondary !py-2 text-sm">Add member</button>
      </form>
      <p className="text-xs text-charcoal-500">Members only see this partner&apos;s records in the partner portal. Finance and reporting viewers can&apos;t edit content.</p>
    </div>
  )
}

const emptyAgreement = (partner) => ({
  reference: '', partnershipModel: partner.partnershipModel, effectiveFrom: '', effectiveTo: '', currencies: [],
  programIds: [], partnerSharePercent: '', deductions: [], refundResponsibility: '', chargebackResponsibility: '',
  affiliateCommissionBearer: '', payoutTerms: '', minimumPayout: { KES: '', USD: '' }, holdingDays: '',
  settlementMethod: 'manual', paystackSubaccountCode: '',
  certificateEligible: false, affiliateEligible: false, bundleEligible: false, sponsorshipTerms: '',
  purchasingArrangement: '', supportContact: '', refundTermsUrl: '', certificateIssuer: '', internalNotes: '',
})

function agreementToForm(a) {
  return {
    reference: a.reference || '', partnershipModel: a.partnershipModel, effectiveFrom: a.effectiveFrom || '',
    effectiveTo: a.effectiveTo || '', currencies: a.currencies, programIds: a.programs.map((p) => p.id),
    partnerSharePercent: a.partnerShareBps == null ? '' : bpsToPercent(a.partnerShareBps), deductions: a.deductions,
    refundResponsibility: a.refundResponsibility || '', chargebackResponsibility: a.chargebackResponsibility || '',
    affiliateCommissionBearer: a.affiliateCommissionBearer || '', payoutTerms: a.payoutTerms || '',
    minimumPayout: Object.fromEntries(CURRENCIES.map((c) => [c, a.minimumPayout[c] ? minorToInput(a.minimumPayout[c].amountMinor, c) : ''])),
    holdingDays: a.holdingDays == null ? '' : String(a.holdingDays), certificateEligible: a.certificateEligible,
    settlementMethod: a.settlementMethod || 'manual', paystackSubaccountCode: a.paystackSubaccountCode || '',
    affiliateEligible: a.affiliateEligible, bundleEligible: a.bundleEligible, sponsorshipTerms: a.sponsorshipTerms || '',
    purchasingArrangement: a.purchasingArrangement || '', supportContact: a.supportContact || '',
    refundTermsUrl: a.refundTermsUrl || '', certificateIssuer: a.certificateIssuer || '', internalNotes: a.internalNotes || '',
  }
}

function AgreementEditor({ partner, agreement, onDone }) {
  const [form, setForm] = useState(() => (agreement ? agreementToForm(agreement) : emptyAgreement(partner)))
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value }))
  const toggle = (k, v) => setForm((f) => ({ ...f, [k]: f[k].includes(v) ? f[k].filter((x) => x !== v) : [...f[k], v] }))
  const wsfShare = (() => {
    const bps = percentToBps(form.partnerSharePercent)
    return bps === null ? '—' : `${bpsToPercent(10000 - bps)}%`
  })()

  async function save(e) {
    e.preventDefault()
    const { body, error } = agreementBody(form)
    if (error) return toast.error(error)
    setBusy(true)
    try {
      if (agreement) await updateAgreement(agreement.id, body, agreement.updatedAt)
      else await createAgreement(partner.id, body)
      toast.success('Draft agreement saved.')
      onDone()
    } catch (err) {
      toast.error(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }
  const radio = (k, options) => (
    <select className={field} value={form[k]} onChange={set(k)}>
      <option value="">Not yet agreed</option>
      {options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
    </select>
  )
  return (
    <form onSubmit={save} className="grid gap-3 border border-taupe-300 bg-taupe-50 p-4 sm:grid-cols-2" aria-label="Agreement editor">
      <p className="text-xs text-charcoal-600 sm:col-span-2">Enter terms exactly as signed. Blank fields stay blank: the agreement can&apos;t be approved until every required term is filled in, and nothing is defaulted.</p>
      <Field label="Contract reference"><input className={field} required value={form.reference} onChange={set('reference')} /></Field>
      <Field label="Partnership model">
        <select className={field} value={form.partnershipModel} onChange={set('partnershipModel')}>
          {PARTNER_MODELS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
      </Field>
      <Field label="Effective from"><input className={field} type="date" value={form.effectiveFrom} onChange={set('effectiveFrom')} /></Field>
      <Field label="Effective to (optional)"><input className={field} type="date" value={form.effectiveTo} onChange={set('effectiveTo')} /></Field>
      <fieldset className="text-sm">
        <legend className="mb-1 text-xs text-charcoal-600">Currencies</legend>
        {CURRENCIES.map((c) => (
          <label key={c} className="mr-4 inline-flex items-center gap-1">
            <input type="checkbox" checked={form.currencies.includes(c)} onChange={() => toggle('currencies', c)} /> {c}
          </label>
        ))}
      </fieldset>
      <fieldset className="text-sm">
        <legend className="mb-1 text-xs text-charcoal-600">Deducted from eligible net sales before the split</legend>
        <label className="mr-4 inline-flex items-center gap-1"><input type="checkbox" checked={form.deductions.includes('processing_fee')} onChange={() => toggle('deductions', 'processing_fee')} /> Actual processing fee</label>
        <label className="inline-flex items-center gap-1"><input type="checkbox" checked={form.deductions.includes('tax')} onChange={() => toggle('deductions', 'tax')} /> Actual tax</label>
      </fieldset>
      <fieldset className="text-sm sm:col-span-2">
        <legend className="mb-1 text-xs text-charcoal-600">Programs covered (provided by this organization)</legend>
        {partner.programs.length === 0 && <p className="text-charcoal-500">This organization doesn&apos;t provide any programs yet.</p>}
        {partner.programs.map((p) => (
          <label key={p.id} className="mr-4 inline-flex items-center gap-1">
            <input type="checkbox" checked={form.programIds.includes(p.id)} onChange={() => toggle('programIds', p.id)} /> {p.title}
          </label>
        ))}
      </fieldset>
      <Field label="Partner share of eligible net sales (%)" hint={`WSF share: ${wsfShare}`}>
        <input className={field} inputMode="decimal" value={form.partnerSharePercent} onChange={set('partnerSharePercent')} />
      </Field>
      <Field label="Holding period (days)"><input className={field} inputMode="numeric" value={form.holdingDays} onChange={set('holdingDays')} /></Field>
      <Field label="Refund liability">{radio('refundResponsibility', LIABILITY)}</Field>
      <Field label="Chargeback liability">{radio('chargebackResponsibility', LIABILITY)}</Field>
      <Field label="Affiliate commission borne by">{radio('affiliateCommissionBearer', BEARERS)}</Field>
      {CURRENCIES.map((c) => (
        <Field key={c} label={`Minimum payout (${c}, optional)`}>
          <input className={field} inputMode="decimal" value={form.minimumPayout[c]}
            onChange={(e) => setForm((f) => ({ ...f, minimumPayout: { ...f.minimumPayout, [c]: e.target.value } }))} />
        </Field>
      ))}
      <div className="sm:col-span-2"><Field label="Settlement terms (as signed)"><textarea className={field} rows={2} value={form.payoutTerms} onChange={set('payoutTerms')} /></Field></div>
      <Field label="Settlement method" hint="Paystack split settlement isn't available yet.">
        <select className={field} value={form.settlementMethod} onChange={set('settlementMethod')}>
          <option value="manual">Manual (recorded in Finance after paying)</option>
        </select>
      </Field>
      <Field label="Paystack subaccount code (optional, reference only)" hint="e.g. ACCT_xxxxxxxx. Never enter bank details.">
        <input className={field} value={form.paystackSubaccountCode} onChange={set('paystackSubaccountCode')} />
      </Field>
      <Field label="Purchasing arrangement (shown at checkout)"><input className={field} value={form.purchasingArrangement} onChange={set('purchasingArrangement')} /></Field>
      <Field label="Learner support contact"><input className={field} value={form.supportContact} onChange={set('supportContact')} /></Field>
      <Field label="Refund terms page (URL)"><input className={field} type="url" value={form.refundTermsUrl} onChange={set('refundTermsUrl')} /></Field>
      <Field label="Certificate issuer (if certificates are approved)"><input className={field} value={form.certificateIssuer} onChange={set('certificateIssuer')} /></Field>
      <fieldset className="space-y-1 text-sm sm:col-span-2">
        <legend className="mb-1 text-xs text-charcoal-600">Explicit approvals (all off unless the contract says otherwise)</legend>
        <label className="mr-4 inline-flex items-center gap-1"><input type="checkbox" checked={form.certificateEligible} onChange={set('certificateEligible')} /> WSF-approved completion certificates (never accreditation)</label>
        <label className="mr-4 inline-flex items-center gap-1"><input type="checkbox" checked={form.affiliateEligible} onChange={set('affiliateEligible')} /> Affiliate referrals</label>
        <label className="inline-flex items-center gap-1"><input type="checkbox" checked={form.bundleEligible} onChange={set('bundleEligible')} /> Bundles</label>
        <p className="text-xs text-charcoal-500">Circle and Lifetime inclusion for partner programs is not available until compensation is decided (owner decision O22).</p>
      </fieldset>
      <div className="sm:col-span-2"><Field label="Sponsorship terms (sponsored model)"><textarea className={field} rows={2} value={form.sponsorshipTerms} onChange={set('sponsorshipTerms')} /></Field></div>
      <div className="sm:col-span-2"><Field label="Internal notes"><textarea className={field} rows={2} value={form.internalNotes} onChange={set('internalNotes')} /></Field></div>
      <div className="flex gap-2 sm:col-span-2">
        <button type="submit" className="btn-primary !py-2 text-sm" disabled={busy}>Save draft</button>
        <button type="button" className="btn-secondary !py-2 text-sm" onClick={() => onDone(false)}>Cancel</button>
      </div>
    </form>
  )
}

function AgreementCard({ agreement, canApprove, onEdit, onChanged }) {
  async function act(action) {
    let reason
    if (REASON_ACTIONS.has(action)) {
      reason = window.prompt(`Reason to ${action} ${agreement.reference} v${agreement.version}:`)
      if (!reason) return
    } else if (action === 'activate' && !window.confirm('Activate these terms? Earlier active versions of this reference are superseded.')) return
    try {
      await agreementAction(agreement.id, action, reason)
      toast.success('Agreement updated.')
      onChanged()
    } catch (err) {
      toast.error(errorMessage(err))
    }
  }
  const actions = (AGREEMENT_ACTIONS[agreement.status] || [])
    .filter(([a]) => canApprove || !['approve', 'activate', 'suspend', 'resume', 'terminate'].includes(a))
  return (
    <li className="space-y-2 border border-taupe-200 p-3 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <strong>{agreement.reference} · v{agreement.version}</strong>
        <span className="text-xs uppercase tracking-wide text-charcoal-600">{agreement.effectiveStatus}</span>
      </div>
      <dl className="grid gap-x-4 gap-y-1 sm:grid-cols-3">
        <div><dt className="text-xs text-charcoal-500">Partner / WSF share</dt><dd>{agreement.partnerShareBps == null ? 'Not set' : `${bpsToPercent(agreement.partnerShareBps)}% / ${bpsToPercent(agreement.wsfShareBps)}%`}</dd></div>
        <div><dt className="text-xs text-charcoal-500">Currencies</dt><dd>{agreement.currencies.join(', ') || '—'}</dd></div>
        <div><dt className="text-xs text-charcoal-500">Effective</dt><dd>{agreement.effectiveFrom || '—'} → {agreement.effectiveTo || 'open'}</dd></div>
        <div className="sm:col-span-3"><dt className="text-xs text-charcoal-500">Programs</dt><dd>{agreement.programs.map((p) => p.title).join(', ') || '—'}</dd></div>
      </dl>
      {agreement.problems.length > 0 && (
        <ul className="list-disc pl-5 text-xs text-burgundy-700" aria-label="Before approval">
          {agreement.problems.map((p) => <li key={p}>{p}</li>)}
        </ul>
      )}
      {agreement.statusReason && <p className="text-xs text-charcoal-600">Reason: {agreement.statusReason}</p>}
      <div className="flex flex-wrap gap-2">
        {agreement.status === 'draft' && <button type="button" className="btn-secondary !py-1 text-sm" onClick={onEdit}>Edit draft</button>}
        {agreement.status === 'draft' && (
          <button type="button" className="text-sm text-burgundy-700 underline"
            onClick={async () => { if (!window.confirm('Delete this draft?')) return; try { await deleteAgreement(agreement.id); onChanged() } catch (err) { toast.error(errorMessage(err)) } }}>
            Delete draft
          </button>
        )}
        {actions.map(([a, label]) => <button key={a} type="button" className="btn-secondary !py-1 text-sm" onClick={() => act(a)}>{label}</button>)}
      </div>
    </li>
  )
}

function Balances({ partnerId }) {
  const [rows, setRows] = useState(null)
  useEffect(() => { fetchPartnerBalances(partnerId).then(setRows).catch(() => setRows(false)) }, [partnerId])
  if (rows === null) return <p className="text-sm text-charcoal-600">Loading…</p>
  if (rows === false) return <p className="text-sm text-charcoal-600">Balances are visible to finance staff.</p>
  const keys = [['grossSales', 'Verified sales'], ['earned', 'Partner allocation'], ['settled', 'Settled'],
    ['outstanding', 'Unsettled'], ['held', 'Held'], ['payableNow', 'Payable now'], ['recoveryDue', 'To recover']]
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      {rows.map((b) => (
        <dl key={b.currency} className="border border-taupe-200 p-3 text-sm">
          <dt className="mb-2 font-semibold">{b.currency}</dt>
          {keys.map(([k, label]) => (
            <div key={k} className="flex justify-between"><span className="text-charcoal-600">{label}</span><span>{b[`${k}Formatted`]}</span></div>
          ))}
          {b.recoveryDueMinor > 0 && <p className="mt-2 text-xs text-burgundy-700">A refund came after this partner was paid. Recovery is not automatic: agree it with the partner, then record it in Finance &gt; Settlements.</p>}
        </dl>
      ))}
    </div>
  )
}

export default function AdminPartnerDetail() {
  const { id } = useParams()
  const user = useSelector((s) => s.auth.user)
  const [partner, setPartner] = useState(null)
  const [editing, setEditing] = useState(null) // 'new' | agreement id
  const can = (perm) => hasPermission(user, perm)
  const load = useCallback(() => fetchPartner(id).then(setPartner).catch(() => setPartner(false)), [id])
  useEffect(() => { load() }, [load])

  if (partner === null) return <p className="text-sm text-charcoal-600">Loading…</p>
  if (partner === false) return <p className="text-sm text-burgundy-700">Partner not found.</p>
  const editingAgreement = typeof editing === 'number' ? partner.agreements.find((a) => a.id === editing) : null
  const doneEditing = () => { setEditing(null); load() }
  return (
    <div className="space-y-6">
      <div>
        <Link to="/admin/partners" className="text-sm text-burgundy-700 underline">← Learning partners</Link>
        <h1 className="mt-2 font-serif text-3xl text-charcoal">{partner.organization.name}</h1>
        <p className="text-sm text-charcoal-600">
          {PARTNER_STATUS_LABELS[partner.status]} · agreement {partner.contractStatus}
          {partner.statusReason ? ` · ${partner.statusReason}` : ''}
        </p>
      </div>
      <Section title="Status"><StatusBar partner={partner} onChanged={load} /></Section>
      <Section title="Profile"><ProfileForm key={partner.updatedAt} partner={partner} onSaved={load} /></Section>
      <Section title="Team members"><Members partner={partner} onChanged={load} /></Section>
      <Section title="Agreements"
        aside={!editing && <button type="button" className="btn-secondary !py-1 text-sm" onClick={() => setEditing('new')}>New agreement</button>}>
        {editing === 'new' && <AgreementEditor partner={partner} onDone={doneEditing} />}
        {editingAgreement && <AgreementEditor partner={partner} agreement={editingAgreement} onDone={doneEditing} />}
        {partner.agreements.length === 0 && !editing && <p className="text-sm text-charcoal-600">No agreements yet.</p>}
        <ul className="space-y-3">
          {partner.agreements.slice().sort((a, b) => b.id - a.id).map((a) => (
            <AgreementCard key={a.id} agreement={a} canApprove={can('finance.manage')} onEdit={() => setEditing(a.id)} onChanged={load} />
          ))}
        </ul>
      </Section>
      {can('finance.view') && <Section title="Balances"><Balances partnerId={partner.id} /></Section>}
    </div>
  )
}
