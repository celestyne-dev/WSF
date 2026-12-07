// Batch D5: Studio discount editor <-> API (pure, float-free).
import { amountStringToMinor } from './bundleForm.js'
import { minorToAmountString } from './money.js'

export const EMPTY_DISCOUNT = {
  code: '', label: '', status: 'disabled', kind: 'percentage', percent: '', fixed: { KES: '', USD: '' },
  currencies: [], scope: 'all', targets: [], startsAt: '', endsAt: '', maxRedemptions: '', maxPerCustomer: '',
  minimum: { KES: '', USD: '' }, firstPurchaseOnly: false, restrictedToAccounts: false, accountEmails: '',
  refundRestoresUse: false,
}

// "12.5" -> 1250 basis points; only up to 2 decimals, 0 < p < 100.
export function percentToBps(text) {
  const value = String(text ?? '').trim()
  if (!/^\d{1,2}(\.\d{1,2})?$/.test(value)) return null
  const [whole, frac = ''] = value.split('.')
  const bps = Number.parseInt(whole, 10) * 100 + Number.parseInt(frac.padEnd(2, '0') || '0', 10)
  return bps >= 1 && bps <= 9999 ? bps : null
}

export function bpsToPercent(bps) {
  if (!Number.isInteger(bps)) return ''
  const frac = String(bps % 100).padStart(2, '0').replace(/0+$/, '')
  return frac ? `${Math.floor(bps / 100)}.${frac}` : String(Math.floor(bps / 100))
}

function money(map) {
  const out = {}
  for (const [cur, text] of Object.entries(map || {})) {
    if (String(text).trim() === '') continue
    out[cur] = amountStringToMinor(text)
  }
  return out
}

function positive(text) {
  const value = String(text ?? '').trim()
  if (!value) return null
  return /^\d+$/.test(value) && Number(value) > 0 ? Number(value) : NaN
}

export function discountToForm(d) {
  if (!d) return { ...EMPTY_DISCOUNT }
  const toText = (map) => Object.fromEntries(['KES', 'USD'].map((c) => [c, map?.[c] != null ? minorToAmountString(map[c], 2) : '']))
  return {
    ...EMPTY_DISCOUNT, code: d.code, label: d.label, status: d.status, kind: d.kind, percent: bpsToPercent(d.percentBps),
    fixed: toText(d.fixedAmounts), currencies: d.currencies || [], scope: d.scope, targets: d.targets || [],
    startsAt: (d.startsAt || '').slice(0, 16), endsAt: (d.endsAt || '').slice(0, 16),
    maxRedemptions: d.maxRedemptions ?? '', maxPerCustomer: d.maxPerCustomer ?? '', minimum: toText(d.minPurchase),
    firstPurchaseOnly: d.firstPurchaseOnly, restrictedToAccounts: d.restrictedToAccounts,
    refundRestoresUse: d.refundRestoresUse, updatedAt: d.updatedAt,
  }
}

// -> { errors, body }. The server re-validates everything.
export function discountFormToPayload(form, { isNew = true } = {}) {
  const errors = {}
  if (!/^[A-Za-z0-9][A-Za-z0-9_-]{2,39}$/.test(form.code.trim())) errors.code = 'Use 3–40 letters, digits, - or _.'
  if (!form.label.trim()) errors.label = 'Give the code an internal name.'
  const body = {
    code: form.code.trim().toUpperCase(), label: form.label.trim(), status: form.status, kind: form.kind,
    currencies: form.currencies, scope: form.scope, targets: form.scope === 'selected' ? form.targets : [],
    startsAt: form.startsAt || null, endsAt: form.endsAt || null,
    firstPurchaseOnly: !!form.firstPurchaseOnly, restrictedToAccounts: !!form.restrictedToAccounts,
    refundRestoresUse: !!form.refundRestoresUse,
  }
  if (form.kind === 'percentage') {
    body.percentBps = percentToBps(form.percent)
    if (body.percentBps == null) errors.percent = 'Enter a percentage above 0 and below 100 (up to 2 decimals).'
  } else {
    body.fixedAmounts = money(form.fixed)
    if (Object.values(body.fixedAmounts).some((v) => v == null)) errors.fixed = 'Amounts are positive, up to 2 decimals.'
    else if (!Object.keys(body.fixedAmounts).length) errors.fixed = 'Give an amount in KES, USD or both.'
  }
  body.minPurchase = money(form.minimum)
  if (Object.values(body.minPurchase).some((v) => v == null)) errors.minimum = 'Minimums are positive, up to 2 decimals.'
  for (const key of ['maxRedemptions', 'maxPerCustomer']) {
    const value = positive(form[key])
    if (Number.isNaN(value)) errors[key] = 'A whole number above zero, or blank for no limit.'
    body[key] = Number.isNaN(value) ? null : value
  }
  if (form.scope === 'selected' && !form.targets.length) errors.targets = 'Choose at least one item, or apply to all.'
  if (form.restrictedToAccounts) {
    const emails = form.accountEmails.split(/[\s,;]+/).map((e) => e.trim()).filter(Boolean)
    // Editing: blank keeps the accounts already set.
    if (emails.length) body.accountEmails = emails
    else if (isNew) errors.accountEmails = 'List the account emails.'
  } else if (isNew) {
    body.accountEmails = []
  }
  if (!isNew && form.updatedAt) body.expectedUpdatedAt = form.updatedAt
  return { errors, body }
}
