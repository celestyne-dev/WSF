// Batch D6b: a live programme or path sponsorship, shown with the wording
// staff approved for the actual arrangement ("Sponsored by", "Supported by"
// or "Developed in partnership with") and the approved disclosure text.
// Nothing is composed here: no claim of authorship, endorsement or
// accreditation. Sponsorship never changes price or access, so this block
// sits apart from the course's pricing and access information.
function safeUrl(url) {
  return typeof url === 'string' && /^https?:\/\//i.test(url) ? url : null
}

export default function SponsorshipNotice({ sponsorships, className = '' }) {
  if (!Array.isArray(sponsorships) || sponsorships.length === 0) return null
  return (
    <aside className={`rounded-card border border-taupe-200 bg-cream-50 p-4 text-sm text-charcoal-700 ${className}`}
      aria-label="Sponsorship" data-testid="sponsorship-notice">
      {sponsorships.map((s, i) => {
        const url = safeUrl(s.sponsorUrl)
        const name = url
          ? <a href={url} target="_blank" rel="sponsored noopener noreferrer" className="font-semibold text-burgundy-600 hover:underline">{s.sponsorName}</a>
          : <strong>{s.sponsorName}</strong>
        return (
          <div key={`${s.sponsorName}-${i}`} className={i > 0 ? 'mt-3 border-t border-taupe-200 pt-3' : ''}>
            <div className="flex items-center gap-3">
              {s.logo?.url && <img src={s.logo.url} alt={s.logo.alt || ''} className="h-8 w-auto max-w-[120px] object-contain" loading="lazy" />}
              <p><span className="text-xs font-semibold uppercase tracking-[0.12em] text-charcoal-600">{s.label}</span>{' '}{name}</p>
            </div>
            {s.acknowledgement && <p className="mt-2 text-charcoal-700">{s.acknowledgement}</p>}
            {s.disclosure && <p className="mt-1 text-xs text-charcoal-600">{s.disclosure}</p>}
          </div>
        )
      })}
    </aside>
  )
}
