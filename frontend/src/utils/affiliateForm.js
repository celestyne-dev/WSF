// Batch D6a: Studio affiliate agreement form <-> API body. Money and rates
// are parsed from strings only (commerceInput), never via floating point,
// and nothing is defaulted: a blank field stays blank (null) so the server
// lists it as missing instead of inventing a term.
import { bpsToPercent, minorToInput, percentToBps, toMinor } from './commerceInput.js'

export const CURRENCIES = ['KES', 'USD']

export const EMPTY_AGREEMENT = {
  commissionKind: 'percentage', commissionPercent: '', fixedKES: '', fixedUSD: '', currencies: [],
  scope: 'selected', targets: [], partnerCoursesEligible: false, attributionDays: '', holdingDays: '',
  minimumKES: '', minimumUSD: '', payoutTerms: '', termsDocumentReference: '', effectiveFrom: '', expiresOn: '',
}

export function agreementToForm(a) {
  if (!a) return { ...EMPTY_AGREEMENT }
  return {
    commissionKind: a.commissionKind || 'percentage',
    commissionPercent: a.commissionBps ? bpsToPercent(a.commissionBps) : '',
    fixedKES: a.commissionFixed?.KES != null ? minorToInput(a.commissionFixed.KES, 'KES') : '',
    fixedUSD: a.commissionFixed?.USD != null ? minorToInput(a.commissionFixed.USD, 'USD') : '',
    currencies: a.currencies || [], scope: a.scope || 'selected', targets: a.targets || [],
    partnerCoursesEligible: !!a.partnerCoursesEligible,
    attributionDays: a.attributionDays == null ? '' : String(a.attributionDays),
    holdingDays: a.holdingDays == null ? '' : String(a.holdingDays),
    minimumKES: a.minimumPayout?.KES != null ? minorToInput(a.minimumPayout.KES, 'KES') : '',
    minimumUSD: a.minimumPayout?.USD != null ? minorToInput(a.minimumPayout.USD, 'USD') : '',
    payoutTerms: a.payoutTerms || '', termsDocumentReference: a.termsDocumentReference || '',
    effectiveFrom: a.effectiveFrom || '', expiresOn: a.expiresOn || '',
  }
}

function wholeDays(text, field, errors) {
  const s = String(text ?? '').trim()
  if (!s) return null
  if (!/^\d+$/.test(s)) { errors[field] = 'Whole days only.'; return null }
  return Number(s)
}

function moneyMap(form, prefix, errors, field) {
  const out = {}
  for (const cur of CURRENCIES) {
    const raw = String(form[`${prefix}${cur}`] ?? '').trim()
    if (!raw) continue
    const minor = toMinor(raw, cur)
    if (minor === null || minor <= 0) errors[field] = `Enter ${cur} as an amount like 1500.00.`
    else out[cur] = minor
  }
  return Object.keys(out).length ? out : null
}

/** Returns { body } or { errors }. */
export function agreementFormToPayload(form) {
  const errors = {}
  const body = {
    commissionKind: form.commissionKind, currencies: CURRENCIES.filter((c) => form.currencies.includes(c)),
    scope: form.scope, targets: form.scope === 'selected' ? form.targets : [],
    partnerCoursesEligible: !!form.partnerCoursesEligible,
    attributionDays: wholeDays(form.attributionDays, 'attributionDays', errors),
    holdingDays: wholeDays(form.holdingDays, 'holdingDays', errors),
    minimumPayout: moneyMap(form, 'minimum', errors, 'minimumPayout'),
    payoutTerms: form.payoutTerms.trim() || null, termsDocumentReference: form.termsDocumentReference.trim() || null,
    effectiveFrom: form.effectiveFrom || null, expiresOn: form.expiresOn || null,
  }
  if (form.commissionKind === 'percentage') {
    const text = String(form.commissionPercent ?? '').trim()
    const bps = text ? percentToBps(text) : null
    if (text && (bps === null || bps < 1)) errors.commissionPercent = 'Enter a percentage from 0.01 to 100.'
    body.commissionBps = bps
    body.commissionFixed = null
  } else {
    body.commissionFixed = moneyMap(form, 'fixed', errors, 'commissionFixed')
    body.commissionBps = null
  }
  return Object.keys(errors).length ? { errors } : { body }
}
