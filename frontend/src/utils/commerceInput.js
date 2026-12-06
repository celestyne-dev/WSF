// Batch D Studio input helpers. Money and percentages are parsed from their
// string form only, never through binary floating point: "1234.50" KES ->
// 123450 minor units, "62.5" % -> 6250 basis points. KES and USD both use
// two decimal places (ISO 4217); more places is an error, never a rounding.
const MINOR_DIGITS = { KES: 2, USD: 2 }

function parseFixed(text, digits) {
  const s = String(text ?? '').trim().replace(/,/g, '')
  const m = /^(\d+)(?:\.(\d*))?$/.exec(s)
  if (!m) return null
  const frac = m[2] || ''
  if (frac.length > digits) return null
  const value = Number(m[1] + frac.padEnd(digits, '0'))
  return Number.isSafeInteger(value) ? value : null
}

/** "1,234.5" (KES) -> 123450; null when invalid or over-precise. */
export function toMinor(text, currency) {
  const digits = MINOR_DIGITS[currency]
  if (digits === undefined) return null
  return parseFixed(text, digits)
}

/** Minor units -> plain decimal string for an input field ("123450" -> "1234.50"). */
export function minorToInput(minor, currency) {
  const digits = MINOR_DIGITS[currency] ?? 2
  if (!Number.isSafeInteger(minor)) return ''
  const neg = minor < 0
  const s = String(Math.abs(minor)).padStart(digits + 1, '0')
  return `${neg ? '-' : ''}${s.slice(0, -digits)}.${s.slice(-digits)}`
}

/** "62.5" -> 6250 basis points; null unless 0..100 with at most 2 decimals. */
export function percentToBps(text) {
  const bps = parseFixed(text, 2)
  return bps === null || bps > 10000 ? null : bps
}

/** 6250 -> "62.5" */
export function bpsToPercent(bps) {
  if (!Number.isSafeInteger(bps)) return ''
  const whole = Math.trunc(bps / 100)
  const frac = String(bps % 100).padStart(2, '0').replace(/0+$/, '')
  return frac ? `${whole}.${frac}` : String(whole)
}

/** Current calendar month minus one, as "YYYY-MM" (the usual statement month). */
export function previousPeriod(now = new Date()) {
  const y = now.getUTCFullYear()
  const m = now.getUTCMonth() // 0-based: the previous month in 1-based terms
  return m === 0 ? `${y - 1}-12` : `${y}-${String(m).padStart(2, '0')}`
}

/** Form -> API body. Returns { body } or { error }. No numbers are guessed. */
export function agreementBody(form) {
  const body = { ...form }
  delete body.partnerSharePercent
  if (form.partnerSharePercent.trim() === '') body.partnerShareBps = null
  else {
    const bps = percentToBps(form.partnerSharePercent)
    if (bps === null) return { error: 'Partner share must be a percentage between 0 and 100 (up to 2 decimals).' }
    body.partnerShareBps = bps
  }
  const minimum = {}
  for (const c of ['KES', 'USD']) {
    const text = (form.minimumPayout[c] || '').trim()
    if (!text) continue
    if (toMinor(text, c) === null) return { error: `Minimum payout (${c}) must be an amount like 1000.00.` }
    minimum[c] = text.replace(/,/g, '')
  }
  body.minimumPayout = minimum
  if (form.holdingDays.trim() === '') body.holdingDays = null
  else if (!/^\d+$/.test(form.holdingDays.trim())) return { error: 'Holding period must be a whole number of days.' }
  else body.holdingDays = Number(form.holdingDays.trim())
  for (const k of ['effectiveFrom', 'effectiveTo', 'refundResponsibility', 'chargebackResponsibility', 'affiliateCommissionBearer']) {
    if (body[k] === '') body[k] = null
  }
  return { body }
}
