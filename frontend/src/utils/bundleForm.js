// Batch D4: course bundle editor <-> API (pure, float-free).
// KES and USD both have 2 minor units; amounts stay strings until here and
// become integer minor units by string math only.
import { minorToAmountString, validateAmountString } from './money.js'

export const BUNDLE_CURRENCIES = ['KES', 'USD']
const MINOR_UNIT = 2

export function amountStringToMinor(text) {
  const value = String(text ?? '').trim()
  if (validateAmountString(value, MINOR_UNIT)) return null
  const [whole, frac = ''] = value.split('.')
  return Number.parseInt(`${whole}${frac.padEnd(MINOR_UNIT, '0')}`, 10)
}

export function bundleToForm(data) {
  return {
    programs: (data?.programs || []).map((p) => ({ id: p.id, title: p.title, problem: p.problem || null })),
    prices: Object.fromEntries(BUNDLE_CURRENCIES.map((c) => [c, data?.prices?.[c] != null ? minorToAmountString(data.prices[c], MINOR_UNIT) : ''])),
    accessTerms: data?.accessTerms || '',
    disclosures: data?.disclosures || '',
    checkoutMode: data?.checkoutMode || 'account',
    availableFrom: (data?.availableFrom || '').slice(0, 16),
    availableUntil: (data?.availableUntil || '').slice(0, 16),
    updatedAt: data?.updatedAt || null,
  }
}

// -> { errors: {field: msg}, body }
export function bundleFormToPayload(form) {
  const errors = {}
  const ids = form.programs.map((p) => p.id)
  if (new Set(ids).size !== ids.length) errors.programs = 'A course can be in a bundle only once.'
  else if (ids.length < 2) errors.programs = 'A bundle needs at least two courses.'
  const prices = {}
  for (const c of BUNDLE_CURRENCIES) {
    const text = String(form.prices[c] ?? '').trim()
    if (!text) continue
    const err = validateAmountString(text, MINOR_UNIT)
    if (err) errors[`price${c}`] = err
    else prices[c] = amountStringToMinor(text)
  }
  if (!Object.keys(prices).length && !errors.priceKES && !errors.priceUSD) errors.prices = 'Give a price in KES, USD or both.'
  const body = {
    programIds: ids, prices,
    accessTerms: form.accessTerms.trim() || null,
    disclosures: form.disclosures.trim() || null,
    checkoutMode: form.checkoutMode,
    availableFrom: form.availableFrom || null,
    availableUntil: form.availableUntil || null,
  }
  if (form.updatedAt) body.expectedUpdatedAt = form.updatedAt
  return { errors, body }
}
