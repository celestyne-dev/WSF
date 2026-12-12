// SEO corrections (Dec 2026): when a public catalogue has nothing listed,
// its empty state points to related sections that do have content, rather
// than ending the visit (and reading as a "soft 404"). Real site sections
// only; no invented listings. Mirrored by CATALOGUE_EMPTY_LINKS in
// backend/app/services/prerender.py (test_seo_corrections checks parity).
export const CATALOGUE_EMPTY_LINKS = {
  events: [
    { to: '/learning', label: 'WSF Learning courses' },
    { to: '/career-hub', label: 'Career Hub' },
    { to: '/newsletter', label: 'WSF Weekly newsletter' },
  ],
  opportunities: [
    { to: '/jobs', label: 'Jobs' },
    { to: '/resources', label: 'Resource Library' },
    { to: '/newsletter', label: 'WSF Weekly newsletter' },
  ],
  shop: [
    { to: '/resources', label: 'Resource Library' },
    { to: '/learning', label: 'WSF Learning courses' },
    { to: '/career-hub', label: 'Career Hub' },
  ],
  directory: [
    { to: '/directory/submit', label: 'Submit your business' },
    { to: '/organizations', label: 'Organizations' },
    { to: '/people', label: 'People Directory' },
  ],
  organizations: [
    { to: '/directory', label: 'Business & Professional Directory' },
    { to: '/people', label: 'People Directory' },
    { to: '/jobs', label: 'Jobs' },
  ],
}
