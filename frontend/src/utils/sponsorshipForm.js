// Batch D6b: Studio sponsorship form <-> API payload. The allowed public
// wording depends on the arrangement (mirrors the server's LABELS_BY_MODEL;
// the server is the authority).
export const SPONSORSHIP_MODELS = [
  ['full_access', 'Fully sponsored access (course is already free)'],
  ['subsidised_access', 'Partially subsidised access (linked discount code)'],
  ['content_development', 'Sponsored content development'],
  ['campaign', 'Sponsored campaign or initiative'],
  ['professional_development', 'Sponsored professional development'],
]

export const LABELS_BY_MODEL = {
  full_access: ['Sponsored by', 'Supported by'],
  subsidised_access: ['Sponsored by', 'Supported by'],
  content_development: ['Supported by', 'Developed in partnership with'],
  campaign: ['Sponsored by', 'Supported by'],
  professional_development: ['Sponsored by', 'Supported by'],
}

export const EMPTY_SPONSORSHIP = {
  sponsorId: '', targetType: 'program', targetId: '', reference: '', sponsorshipModel: 'campaign',
  acknowledgementLabel: 'Sponsored by', acknowledgementText: '', disclosureText: '', logo: null,
  startsOn: '', endsOn: '', termsSummary: '', accessArrangement: '', discountCodeId: '', reportingPermitted: false,
}

export function sponsorshipToForm(s) {
  if (!s) return { ...EMPTY_SPONSORSHIP }
  return {
    sponsorId: s.sponsor?.id ? String(s.sponsor.id) : '',
    targetType: s.target?.type || 'program',
    targetId: s.target?.id ? String(s.target.id) : '',
    reference: s.reference || '',
    sponsorshipModel: s.sponsorshipModel || 'campaign',
    acknowledgementLabel: s.acknowledgementLabel || 'Sponsored by',
    acknowledgementText: s.acknowledgementText || '',
    disclosureText: s.disclosureText || '',
    logo: s.logoMediaId ? { id: s.logoMediaId, mediaPath: s.logoUrl } : null,
    startsOn: s.startsOn || '',
    endsOn: s.endsOn || '',
    termsSummary: s.termsSummary || '',
    accessArrangement: s.accessArrangement || '',
    discountCodeId: s.discountCode?.id ? String(s.discountCode.id) : '',
    reportingPermitted: !!s.reportingPermitted,
  }
}

const ACTIVE_EDITABLE = ['endsOn', 'reportingPermitted']

// { errors, body } — `status` limits an active sponsorship to the fields
// that may still change; `canLinkCode` leaves the code out for staff who
// can't link one (the server checks it too).
export function sponsorshipFormToPayload(form, { status = 'draft', canLinkCode = false } = {}) {
  const errors = {}
  if (!form.sponsorId) errors.sponsorId = 'Choose a sponsor.'
  if (!form.targetId) errors.targetId = 'Choose a programme or path.'
  if (!form.reference.trim()) errors.reference = "Enter the sponsorship agreement's reference."
  if (!(LABELS_BY_MODEL[form.sponsorshipModel] || []).includes(form.acknowledgementLabel)) {
    errors.acknowledgementLabel = "This wording doesn't fit the kind of sponsorship."
  }
  if (form.startsOn && form.endsOn && form.endsOn < form.startsOn) errors.endsOn = "The end date can't be before the start date."
  const body = {
    sponsorId: Number(form.sponsorId) || null,
    target: { type: form.targetType, id: Number(form.targetId) || null },
    reference: form.reference.trim(),
    sponsorshipModel: form.sponsorshipModel,
    acknowledgementLabel: form.acknowledgementLabel,
    acknowledgementText: form.acknowledgementText.trim() || null,
    disclosureText: form.disclosureText.trim() || null,
    logoMediaId: form.logo?.id || null,
    startsOn: form.startsOn || null,
    endsOn: form.endsOn || null,
    termsSummary: form.termsSummary.trim() || null,
    accessArrangement: form.accessArrangement.trim() || null,
    reportingPermitted: !!form.reportingPermitted,
  }
  if (canLinkCode && form.sponsorshipModel === 'subsidised_access') body.discountCodeId = Number(form.discountCodeId) || null
  if (status === 'active') {
    return { errors: form.startsOn && form.endsOn && form.endsOn < form.startsOn ? { endsOn: errors.endsOn } : {},
      body: Object.fromEntries(ACTIVE_EDITABLE.map((k) => [k, body[k]])) }
  }
  return { errors, body }
}

// The card's one line: "Supported by Fictional Foundation".
export function sponsorshipLine(sponsorship) {
  if (!sponsorship?.label || !sponsorship?.sponsorName) return ''
  return `${sponsorship.label} ${sponsorship.sponsorName}`
}

// A report value: null means withheld because the group is small.
export function reportValue(n, threshold) {
  return n === null || n === undefined ? `fewer than ${threshold}` : String(n)
}
