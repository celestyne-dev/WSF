// The workplace addresses this listing states (on-site/hybrid only), so
// the page shows everything its JobPosting markup says. Never for remote.
export function jobAddressLines(job) {
  if (!job || job.workMode === 'Remote') return []
  const line = (street, city, region, postal, country) => [street, city, region, postal, country].filter(Boolean).join(', ')
  const lines = []
  if (job.streetAddress || job.addressRegion || job.postalCode) {
    lines.push(line(job.streetAddress, job.city, job.addressRegion, job.postalCode, job.country?.name))
  }
  for (const loc of job.additionalLocations || []) {
    const text = line(loc.streetAddress, loc.city, loc.region, loc.postalCode, loc.countryCode)
    if (text) lines.push(text)
  }
  return [...new Set(lines)]
}
