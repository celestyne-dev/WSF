// Batch D7: rows of the platform commerce report, in display order. Each
// currency is shown on its own: KES and USD are never added together.
// Rows marked `owed` are money held for others, never WSF income.
export const REPORT_ROWS = [
  ['grossMinor', 'Gross verified sales (customer payments)'],
  ['discountsMinor', 'Discounts given'],
  ['refundsMinor', 'Refunds recorded'],
  ['chargebacksMinor', 'Chargebacks not won'],
  ['netRevenueMinor', 'Net sales'],
  ['partnerEarningsMinor', 'Partner earnings (owed to partners)', 'owed'],
  ['affiliateCommissionsMinor', 'Affiliate commissions (owed to affiliates)', 'owed'],
  ['wsfRetainedBeforeFeesMinor', 'WSF retained, before unreconciled provider fees'],
  ['knownProviderFeesMinor', 'Provider fees reconciled so far'],
]

// Settlement status. "Owed" figures are derived from verified sales minus
// what has been recorded as paid; nothing is reserved or approved first.
export const SETTLEMENT_ROWS = [
  ['partnersOwedMinor', 'Owed to partners, not yet settled', 'owed'],
  ['affiliatesOwedMinor', 'Owed to affiliates, not yet paid', 'owed'],
  ['settlementsPaidMinor', 'Settlements recorded as paid in the period'],
  ['recoveryDueMinor', 'To recover (refunded after the party was paid)'],
  ['recoveriesReceivedMinor', 'Recoveries recorded in the period'],
]

export const KIND_LABELS = {
  resource: 'Resources', wsf_course: 'WSF courses', partner_course: 'Partner courses', bundle: 'Bundles',
}

export const CHECK_LABELS = {
  verified_without_access: 'Verified payment without access',
  provider_mismatch: 'Provider reference mismatch',
  incorrect_currency: 'Currency mismatch',
  incorrect_amount: 'Amount mismatch',
  discount_redemption: 'Discount use not recorded',
  missing_partner_sale: 'Partner sale not recorded',
  duplicate_revenue: 'Revenue recorded twice',
  unreconciled_refund: 'Refund not reflected in access or earnings',
  access_without_source: 'Access without a payment',
  recovery_due: 'Refunded after the party was paid (recovery due)',
  duplicate_settlement: 'Paid by Paystack split and also settled manually',
  settlement_mismatch: 'Settlement amount differs from its records',
}

export const checkLabel = (check) => CHECK_LABELS[check] || check

// A row is shown as formatted by the server; a missing value shows a dash.
export function cell(block, key) {
  const formatted = block?.[key.replace(/Minor$/, 'Formatted')]
  return formatted ?? '—'
}

export function monthStart(today = new Date()) {
  const y = today.getFullYear()
  const m = String(today.getMonth() + 1).padStart(2, '0')
  return `${y}-${m}-01`
}

export function isoDay(d = new Date()) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
