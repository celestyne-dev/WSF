import { apiClient, USE_MOCK, STUDIO_EDITOR_REQUEST, withExpectedVersion } from './client'
import { delay } from './mockUtils'
import { mapMediaRef } from '../utils/media'

// The mock newsletter dataset is only needed when VITE_USE_MOCK=true —
// dynamic-imported so a real-mode production build never fetches it.
let _mockNewsletter
async function loadMockNewsletter() {
  if (!_mockNewsletter) _mockNewsletter = await import('../mock/newsletter')
  return _mockNewsletter
}

export function mapSubscriber(s) {
  if (!s) return null
  return {
    id: s.id,
    email: s.email,
    firstName: s.first_name || '',
    lastName: s.last_name || '',
    status: s.status,
    source: s.placement || '',
    country: s.country ? { code: s.country.code, name: s.country.name } : null,
    interests: Array.isArray(s.interests) ? s.interests.map((t) => ({ id: t.id, slug: t.slug, name: t.name })) : [],
    interestSlugs: Array.isArray(s.interests) ? s.interests.map((t) => t.slug) : [],
    subscribedAt: s.subscribed_at || null,
    unsubscribedAt: s.unsubscribed_at || null,
    confirmedAt: s.confirmed_at || null,
    consentAt: s.consent_at || null,
    consentVersion: s.consent_version || '',
    consentSource: s.consent_source || '',
    unsubscribeSource: s.unsubscribe_source || '',
    unsubscribeReason: s.unsubscribe_reason || '',
  }
}

// Double opt-in link (backend POST /newsletter/confirm). Never throws.
export async function confirmNewsletterSubscription(token) {
  try {
    const { data } = await apiClient.post('/newsletter/confirm', { token })
    return { success: true, result: data.result }
  } catch (err) {
    return { success: false, code: err.apiError?.code, message: err.apiError?.message || 'This confirmation link isn’t valid.' }
  }
}

export function mapIssue(i) {
  if (!i) return null
  return {
    id: i.id,
    slug: i.slug,
    issueNumber: i.issue_number ?? null,
    title: i.title || '',
    subject: i.subject,
    preheader: i.preheader || '',
    content: Array.isArray(i.content) ? i.content : [],
    coverMedia: mapMediaRef(i.cover_media) || null,
    summary: i.summary || '',
    featuredArticle: i.featured_article || null,
    featuredArticleSlug: i.featured_article?.slug || null,
    status: i.status || 'draft',
    audienceFilter: i.audience_filter || null,
    scheduledAt: i.scheduled_at || null,
    sendTimezone: i.send_timezone || 'UTC',
    sentAt: i.sent_at || null,
    estimatedRecipients: i.estimated_recipients ?? null,
    createdAt: i.created_at || null,
    updatedAt: i.updated_at || null,
  }
}

// ---------------------------------------------------------------------------
// Public
// ---------------------------------------------------------------------------

export async function subscribeToNewsletter(payload) {
  if (!USE_MOCK) {
    try {
      const { data } = await apiClient.post('/newsletter/subscribe', payload)
      return { success: true, message: 'Almost done: check your inbox and click the link to confirm your subscription.', subscriber: data }
    } catch (err) {
      return { success: false, message: err.apiError?.message || 'Something went wrong. Please try again.', code: err.apiError?.code }
    }
  }
  return delay({ success: true, message: 'Almost done: check your inbox and click the link to confirm your subscription.' }, 500)
}

export async function unsubscribeByEmail(email) {
  if (!USE_MOCK) {
    const { data } = await apiClient.post('/newsletter/unsubscribe', { email })
    return data
  }
  return delay({ status: 'unsubscribed' }, 300)
}

export async function unsubscribeByToken(token) {
  if (!USE_MOCK) {
    const { data } = await apiClient.get(`/newsletter/unsubscribe/${token}`)
    return data
  }
  return delay({ email: 'reader@example.com', status: 'unsubscribed' }, 300)
}

export async function fetchNewsletterArchive(params = {}) {
  if (!USE_MOCK) {
    const [issuesRes, statsRes] = await Promise.all([
      apiClient.get('/newsletter/issues', { params }),
      apiClient.get('/newsletter/stats'),
    ])
    return {
      issues: issuesRes.data.items.map(mapIssue),
      stats: {
        subscriberCount: statsRes.data.subscriberCount ?? 0,
        openRate: statsRes.data.openRate ?? null,
        weeklySends: statsRes.data.weeklySends ?? null,
      },
    }
  }
  const { newsletterIssues, newsletterStats } = await loadMockNewsletter()
  return delay({ issues: newsletterIssues, stats: newsletterStats })
}

export async function fetchNewsletterIssueBySlug(slug) {
  if (!USE_MOCK) {
    try {
      const { data } = await apiClient.get(`/newsletter/issues/${slug}`)
      return mapIssue(data)
    } catch (err) {
      if (err.response?.status === 404) return null
      throw err
    }
  }
  const { newsletterIssues } = await loadMockNewsletter()
  return delay(newsletterIssues.find((i) => i.slug === slug) || null)
}

// ---------------------------------------------------------------------------
// Admin: subscribers
// ---------------------------------------------------------------------------

export async function fetchSubscribers(params = {}) {
  const { data } = await apiClient.get('/newsletter/subscribers', { params })
  return { ...data, items: data.items.map(mapSubscriber) }
}

export async function fetchSubscriber(id) {
  const { data } = await apiClient.get(`/newsletter/subscribers/${id}`)
  return mapSubscriber(data)
}

export async function updateSubscriber(id, payload) {
  const { data } = await apiClient.patch(`/newsletter/subscribers/${id}`, {
    firstName: payload.firstName || undefined,
    lastName: payload.lastName || undefined,
    countryCode: payload.countryCode || undefined,
    topicSlugs: payload.interestSlugs || undefined,
  })
  return mapSubscriber(data)
}

export async function suppressSubscriber(id, reason) {
  const { data } = await apiClient.post(`/newsletter/subscribers/${id}/suppress`, reason ? { reason } : {})
  return mapSubscriber(data)
}

// Legacy (pre-double-opt-in) subscribers only: emails them a confirmation link.
export async function requestSubscriberConfirmation(id) {
  const { data } = await apiClient.post(`/newsletter/subscribers/${id}/request-confirmation`)
  return mapSubscriber(data)
}

// Bounced/complained address: reactivates ONLY if the person has already
// confirmed fresh consent; records the staff deliverability review.
export async function approveDeliverabilityReview(id, note) {
  const { data } = await apiClient.post(`/newsletter/subscribers/${id}/deliverability-review`, { note })
  return mapSubscriber(data)
}

// Unsubscribes reported by an external sending service (CSV text).
export async function importSuppressions({ provider, csv, filename, kind = 'unsubscribed' }) {
  const { data } = await apiClient.post('/newsletter/subscribers/suppression-import', { provider, csv, filename, kind })
  return data
}

// Triggers a browser download of the CSV export rather than returning
// parsed data — subscriber export is a file-download action, not
// something a page renders.
export async function exportSubscribers(params = {}) {
  const response = await apiClient.get('/newsletter/subscribers/export', { params, responseType: 'blob' })
  const url = window.URL.createObjectURL(new Blob([response.data], { type: 'text/csv' }))
  const link = document.createElement('a')
  link.href = url
  link.setAttribute('download', `newsletter-subscribers-${new Date().toISOString().slice(0, 10)}.csv`)
  document.body.appendChild(link)
  link.click()
  link.remove()
  window.URL.revokeObjectURL(url)
}

// ---------------------------------------------------------------------------
// Admin: issues / campaigns
// ---------------------------------------------------------------------------

export async function fetchNewsletterIssues(params = {}) {
  const { data } = await apiClient.get('/newsletter/issues', { params })
  return { ...data, items: data.items.map(mapIssue) }
}

function toIssuePayload(form) {
  return {
    title: form.title,
    subject: form.subject,
    preheader: form.preheader || undefined,
    slug: form.slug || undefined,
    issueNumber: form.issueNumber === '' || form.issueNumber == null ? undefined : Number(form.issueNumber),
    content: form.content || [],
    coverMediaId: form.coverMedia?.id || undefined,
    summary: form.summary || undefined,
    featuredArticleSlug: form.featuredArticleSlug || undefined,
    status: form.status || 'draft',
    audienceFilter: form.audienceFilter || undefined,
    scheduledAt: form.scheduledAt || undefined,
    sendTimezone: form.sendTimezone || 'UTC',
  }
}

export async function createNewsletterIssue(form) {
  const { data } = await apiClient.post('/newsletter/issues', toIssuePayload(form))
  return mapIssue(data)
}

export async function updateNewsletterIssue(slug, form, expectedUpdatedAt) {
  const { data } = await apiClient.put(`/newsletter/issues/${slug}`, withExpectedVersion(toIssuePayload(form), expectedUpdatedAt), STUDIO_EDITOR_REQUEST)
  return mapIssue(data)
}

// Records that staff sent this issue through an external service (WSF sends nothing itself).
export async function recordExternalSend(slug, { providerName, externalReference, recipientCount, sentAt, note }) {
  const { data } = await apiClient.post(`/newsletter/issues/${slug}/record-send`, {
    providerName, externalReference: externalReference || undefined, recipientCount: Number(recipientCount),
    sentAt: sentAt ? new Date(sentAt).toISOString() : undefined, note: note || undefined,
  })
  return mapIssue(data)
}

export async function fetchSendRecords(slug) {
  const { data } = await apiClient.get(`/newsletter/issues/${slug}/send-records`)
  return data.records
}

// Downloads this issue's confirmed recipients as CSV (recorded as an export).
export async function exportIssueRecipients(slug) {
  const response = await apiClient.get(`/newsletter/issues/${slug}/export`, { responseType: 'blob' })
  const url = window.URL.createObjectURL(new Blob([response.data], { type: 'text/csv' }))
  const link = document.createElement('a')
  link.href = url
  link.setAttribute('download', `wsf-weekly-${slug}-recipients.csv`)
  document.body.appendChild(link)
  link.click()
  link.remove()
  window.URL.revokeObjectURL(url)
}

export async function archiveNewsletterIssue(slug) {
  const { data } = await apiClient.post(`/newsletter/issues/${slug}/archive`)
  return mapIssue(data)
}

export async function estimateAudience(audienceFilter) {
  const { data } = await apiClient.post('/newsletter/audience-estimate', { audienceFilter: audienceFilter || undefined })
  return data.estimatedRecipients
}

export async function fetchNewsletterOverview() {
  const { data } = await apiClient.get('/newsletter/overview')
  return {
    activeSubscribers: data.activeSubscribers,
    newSubscribers30d: data.newSubscribers30d,
    unsubscribedCount: data.unsubscribedCount,
    draftIssues: data.draftIssues,
    pendingSubscribers: data.pendingSubscribers,
    legacyUnconfirmed: data.legacyUnconfirmed,
    readyIssues: data.readyIssues,
    sentIssues: data.sentIssues,
    compliance: data.compliance || null,
  }
}

// Hardening C3: is the postal address needed for marketing email set, and
// which workflows depend on it (staff who manage or export the newsletter).
export async function fetchEmailCompliance() {
  const { data } = await apiClient.get('/newsletter/compliance')
  return data
}

export async function fetchNewsletterSender() {
  const { data } = await apiClient.get('/newsletter/sender')
  return data
}
