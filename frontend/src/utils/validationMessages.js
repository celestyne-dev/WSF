// Turns the backend's field-level validation details ({field: [messages]}
// or nested {field: {index: [messages]}}) into readable sentences naming
// the Studio section, so a failed save never shows a bare "Validation failed."
const ARTICLE_FIELD_LABELS = {
  title: 'Title',
  slug: 'URL slug',
  authorSlug: 'Author',
  coAuthorSlugs: 'Co-authors',
  categorySlug: 'Category',
  seriesSlug: 'Series',
  topicSlugs: 'Topics',
  tagSlugs: 'Tags',
  relatedPersonSlugs: 'Relationships → People',
  relatedOrganizationSlugs: 'Relationships → Organizations',
  relatedArticleSlugs: 'Related articles',
  experts: 'Review & provenance',
  editorialUpdatedAt: 'Review & provenance → Updated date',
  publishDate: 'Publish date',
  readingTime: 'Reading time',
  heroMediaId: 'Hero image',
  seo: 'SEO',
  content: 'Content',
  sources: 'Sources',
  commentsMode: 'Comments',
  commentsCloseAfterDays: 'Comments → close after',
  aiInvolvement: 'AI involvement',
  sponsorId: 'Sponsor',
}

function flatten(value) {
  if (Array.isArray(value)) return value.flatMap(flatten)
  if (value && typeof value === 'object') return Object.values(value).flatMap(flatten)
  return value == null ? [] : [String(value)]
}

export function describeValidationDetails(details, labels = ARTICLE_FIELD_LABELS, limit = 3) {
  if (!details || typeof details !== 'object') return null
  const lines = Object.entries(details).map(([field, value]) => {
    const messages = [...new Set(flatten(value))]
    return `${labels[field] || field}: ${messages.join(' ')}`
  })
  if (!lines.length) return null
  const shown = lines.slice(0, limit).join(' · ')
  return lines.length > limit ? `${shown} · and ${lines.length - limit} more` : shown
}
