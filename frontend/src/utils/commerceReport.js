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

export const PAYOUT_ROWS = [
  ['obligationsOutstandingMinor', 'Owed to partners and affiliates, not yet paid', 'owed'],
  ['payoutsInProgressMinor', 'Payouts proposed or approved (not yet paid)', 'owed'],
  ['payoutsCompletedMinor', 'Payouts completed (recorded as paid)'],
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
  missing_partner_ledger: 'Partner sale missing from the ledger',
  duplicate_revenue: 'Revenue recorded twice',
  unreconciled_refund: 'Refund not reflected in access or ledger',
  access_without_source: 'Access without a payment',
  duplicate_payout: 'Payout reference used twice',
  negative_balance: 'Negative balance',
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
