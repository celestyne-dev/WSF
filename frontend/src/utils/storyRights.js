// Story submission rights as shown to editors (Phase 5). Values recorded
// before these fields existed are null and must read "Not recorded" —
// never a guessed "Given".
export const ATTRIBUTION_LABELS = { full_name: 'Full name', first_name: 'First name only', anonymous: 'Anonymous' }

export function recordedConsent(value) {
  if (value === null || value === undefined) return 'Not recorded'
  return value ? 'Given' : 'Not given'
}

export function attributionLabel(value) {
  return ATTRIBUTION_LABELS[value] || 'Not recorded'
}
