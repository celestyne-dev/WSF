import { apiClient } from './client'
import { mapPriceOptions } from './payments'
import { notifyAdViewerChanged } from './ads'

// WSF Circle — provider-neutral premium membership. See backend
// app/models/circle.py / app/services/circle.py / app/api/v1/circle.py.
//
// Module 4 adds the two functions below (startCircleCheckout,
// getCirclePaymentStatus) for the Paystack-backed self-service checkout
// flow — see app/services/circle_payments.py (Modules 2/3). Entitlement
// itself is still never decided here or anywhere else in the frontend:
// the backend is the sole authority on whether a payment succeeded and
// whether membership is active (CircleMeResource/CirclePaymentStatusResource
// remain GET-only from this module's point of view). Nothing in this file
// ever sends amount, currency, email, user id, or payment/membership
// status to the backend — checkout takes only a plan slug, exactly as
// app/api/v1/circle.py's CircleCheckoutResource expects.

// Handles both shapes GET /circle/plans can return from the SAME
// endpoint: the public, already-camelCase build_public_plan_payload()
// subset (no id/status/displayOrder/manageBillingUrl/timestamps), and
// the admin AutoSchema's full snake_case dump — same dual-read
// convention as api/products.js's mapProduct().
export function mapCirclePlan(p) {
  if (!p) return null
  return {
    id: p.id ?? null,
    slug: p.slug,
    name: p.name,
    shortDescription: p.short_description ?? p.shortDescription ?? '',
    description: Array.isArray(p.description) ? p.description : [],
    billingInterval: p.billing_interval || p.billingInterval || 'monthly',
    // Lifetime: one-time purchase, no renewal (server-computed when present).
    isLifetime: p.isLifetime ?? (p.billing_interval || p.billingInterval) === 'lifetime',
    // Founding Lifetime offer + real seat availability (server-computed).
    isFounding: p.isFounding ?? !!p.is_founding,
    maxMembers: p.max_members ?? p.maxMembers ?? null,
    availability: p.availability || { limited: false, maxMembers: null, remaining: null, full: false },
    // Legacy whole-unit price/currency (compatibility only) — display and
    // checkout use `prices`.
    price: p.price ?? 0,
    currency: p.currency || 'KES',
    prices: mapPriceOptions(p.prices),
    defaultCurrency: p.defaultCurrency || null,
    status: p.status || 'active',
    featured: !!p.featured,
    displayOrder: p.display_order ?? p.displayOrder ?? 0,
    checkoutUrl: p.checkout_url ?? p.checkoutUrl ?? null,
    checkoutAvailable: p.checkoutAvailable ?? !!(p.checkout_url ?? p.checkoutUrl),
    manageBillingUrl: p.manage_billing_url ?? p.manageBillingUrl ?? null,
    benefits: Array.isArray(p.benefits) ? p.benefits : [],
    seo: p.seo || {},
    createdAt: p.created_at || null,
    updatedAt: p.updated_at || null,
  }
}

// Handles both the admin AutoSchema's full snake_case dump (GET
// /circle/subscriptions*) and the owner-safe, already-camelCase
// build_owner_subscription_payload() shape (GET /circle/me) — provider
// customer/subscription ids and payment reference are simply absent from
// the owner shape, never present to map.
export function mapCircleSubscription(s) {
  if (!s) return null
  return {
    id: s.id,
    status: s.status,
    source: s.source || null,
    provider: s.provider || null,
    providerCustomerId: s.provider_customer_id ?? s.providerCustomerId ?? null,
    providerSubscriptionId: s.provider_subscription_id ?? s.providerSubscriptionId ?? null,
    paymentReference: s.payment_reference ?? s.paymentReference ?? null,
    startsAt: s.starts_at ?? s.startsAt ?? null,
    currentPeriodStart: s.current_period_start ?? s.currentPeriodStart ?? null,
    currentPeriodEnd: s.current_period_end ?? s.currentPeriodEnd ?? null,
    cancelAtPeriodEnd: !!(s.cancel_at_period_end ?? s.cancelAtPeriodEnd),
    cancelledAt: s.cancelled_at ?? s.cancelledAt ?? null,
    endedAt: s.ended_at ?? s.endedAt ?? null,
    createdAt: s.created_at || null,
    updatedAt: s.updated_at || null,
    plan: s.plan ? mapCirclePlan(s.plan) : null,
    // No renewal and no expiry date for a lifetime membership.
    isLifetime: s.isLifetime ?? (s.plan?.billing_interval || s.plan?.billingInterval) === 'lifetime',
    foundingLifetime: !!(s.foundingLifetime ?? s.founding_lifetime),
    // Server-computed: "Lifetime Member" / "Founding Lifetime Member" while
    // the membership grants access, else null.
    memberBadge: s.memberBadge || null,
    user: s.user ? { id: s.user.id, fullName: s.user.full_name || s.user.fullName, email: s.user.email } : null,
  }
}

function buildPlanPayload(payload) {
  return {
    name: payload.name,
    slug: payload.slug || undefined,
    shortDescription: payload.shortDescription || undefined,
    description: payload.description,
    billingInterval: payload.billingInterval || undefined,
    // Checkout Phase 1: `prices` replaces the plan's price rows; the legacy
    // `currency` is still required by the API (the plan's primary
    // currency), the legacy whole-unit `price` is no longer edited.
    ...(payload.prices ? { prices: payload.prices } : { price: payload.price }),
    currency: payload.currency || undefined,
    status: payload.status || undefined,
    featured: payload.featured,
    displayOrder: payload.displayOrder,
    checkoutUrl: payload.checkoutUrl || undefined,
    manageBillingUrl: payload.manageBillingUrl || (payload.manageBillingUrl === null ? null : undefined),
    benefits: payload.benefits,
    seo: payload.seo || undefined,
    // Optional seat limit (null = unlimited) and Founding Lifetime flag.
    ...('maxMembers' in payload ? { maxMembers: payload.maxMembers } : {}),
    ...('isFounding' in payload ? { isFounding: !!payload.isFounding } : {}),
  }
}

// ---------------------------------------------------------------------------
// Public
// ---------------------------------------------------------------------------

export async function fetchCirclePlans(params = {}) {
  const { data } = await apiClient.get('/circle/plans', { params })
  return (data || []).map(mapCirclePlan)
}

export async function fetchCirclePlan(slug) {
  const { data } = await apiClient.get(`/circle/plans/${slug}`)
  return mapCirclePlan(data)
}

// ---------------------------------------------------------------------------
// Authenticated owner (/circle/me) — GET only, by design: payment
// activation is admin/provider-side only, never a self-service action.
// ---------------------------------------------------------------------------

// AdSense Phase 3: the last membership state this tab saw, so a change
// (activation, upgrade, expiry) drops cached advertising answers at once.
let lastSeenAccess = null

export async function fetchMyCircleMembership() {
  const { data } = await apiClient.get('/circle/me')
  const seen = `${!!data?.hasAccess}|${data?.tier || ''}`
  if (lastSeenAccess !== null && seen !== lastSeenAccess) notifyAdViewerChanged()
  lastSeenAccess = seen
  return {
    hasAccess: !!data?.hasAccess,
    // Server-computed (yearly OR lifetime) — never re-derive from the plan's
    // billing interval on the client.
    yearlyLevelAccess: !!data?.yearlyLevelAccess,
    lifetimeAccess: !!data?.lifetimeAccess,
    tier: data?.tier || null,
    subscription: mapCircleSubscription(data?.subscription),
  }
}

// Phase 1 staff-assisted enrollment — creates a staff-reviewable lead
// only (reuses the Contact Inquiries inbox server-side; see
// CircleMembershipRequestResource, backend/app/api/v1/circle.py). Never
// activates or affects a CircleSubscription in any way. Still available
// in Module 4 as the secondary/fallback path — see CirclePage.jsx.
export async function requestCircleMembership({ planSlug, note } = {}) {
  const { data } = await apiClient.post('/circle/membership-requests', {
    planSlug: planSlug || undefined,
    note: note || undefined,
  })
  return { reference: data?.reference, status: data?.status }
}

// ---------------------------------------------------------------------------
// Module 4 — Paystack checkout (authenticated owner only). The request
// body is deliberately empty: `planSlug` is the only input, carried in the
// URL, and the backend derives amount/currency/billing interval/customer
// email itself from the database and the authenticated session (see
// start_circle_checkout's own docstring) — there is nothing for the
// frontend to send even if it wanted to.
// ---------------------------------------------------------------------------

// Checkout Phase 1: the ONLY thing the browser may send is which of the
// plan's own price currencies to pay in — never an amount/email/user.
export async function startCircleCheckout(planSlug, currency) {
  const { data } = await apiClient.post(
    `/circle/plans/${encodeURIComponent(planSlug)}/checkout`,
    currency ? { currency } : undefined,
  )
  return { reference: data?.reference, authorizationUrl: data?.authorizationUrl }
}

// The callback page's one source of truth for whether a payment succeeded
// — see CircleCheckoutCallbackPage.jsx. `reference` here is only ever used
// as an opaque lookup key; the backend (owner-scoped — see
// get_circle_payment_or_404) decides everything else.
export async function getCirclePaymentStatus(reference) {
  const { data } = await apiClient.get(`/circle/payments/${encodeURIComponent(reference)}`)
  if (data?.membershipActivated) notifyAdViewerChanged()
  return {
    reference: data?.reference,
    status: data?.status,
    membershipActivated: !!data?.membershipActivated,
    reconciliationRequired: !!data?.reconciliationRequired,
    reason: data?.reason || null,
  }
}

// ---------------------------------------------------------------------------
// Admin — plans (circle.manage)
// ---------------------------------------------------------------------------

export async function fetchAdminCirclePlans(params = {}) {
  const { data } = await apiClient.get('/circle/plans', { params })
  return (data || []).map(mapCirclePlan)
}

export async function fetchAdminCirclePlan(slug) {
  const { data } = await apiClient.get(`/circle/plans/${slug}`)
  return mapCirclePlan(data)
}

export async function createCirclePlan(payload) {
  const { data } = await apiClient.post('/circle/plans', buildPlanPayload(payload))
  return mapCirclePlan(data)
}

export async function updateCirclePlan(slug, payload) {
  const { data } = await apiClient.patch(`/circle/plans/${slug}`, buildPlanPayload(payload))
  return mapCirclePlan(data)
}

export async function deleteCirclePlan(slug) {
  await apiClient.delete(`/circle/plans/${slug}`)
}

// ---------------------------------------------------------------------------
// Admin — subscriptions/memberships (circle.manage)
// ---------------------------------------------------------------------------

export async function fetchCircleSubscriptions(params = {}) {
  const { data } = await apiClient.get('/circle/subscriptions', { params })
  return { ...data, items: data.items.map(mapCircleSubscription) }
}

export async function fetchCircleSubscription(id) {
  const { data } = await apiClient.get(`/circle/subscriptions/${id}`)
  return mapCircleSubscription(data)
}

// Staff records a subscription for an EXISTING WSF account, found by
// exact normalized email — never an arbitrary userId (see backend
// app/api/v1/circle.py's CircleSubscriptionListResource.post).
export async function createCircleSubscription(payload) {
  const body = {
    email: payload.email,
    planId: payload.planId,
    status: payload.status || undefined,
    source: payload.source,
    provider: payload.provider || undefined,
    providerCustomerId: payload.providerCustomerId || undefined,
    providerSubscriptionId: payload.providerSubscriptionId || undefined,
    paymentReference: payload.paymentReference || undefined,
    startsAt: payload.startsAt || undefined,
    currentPeriodStart: payload.currentPeriodStart || undefined,
    currentPeriodEnd: payload.currentPeriodEnd || undefined,
    cancelAtPeriodEnd: payload.cancelAtPeriodEnd,
  }
  const { data } = await apiClient.post('/circle/subscriptions', body)
  return mapCircleSubscription(data)
}

// Partial update — only keys actually present in `payload` are sent.
export async function updateCircleSubscription(id, payload = {}) {
  const body = {}
  const fieldKeys = [
    'status', 'provider', 'providerCustomerId', 'providerSubscriptionId', 'paymentReference',
    'startsAt', 'currentPeriodStart', 'currentPeriodEnd', 'cancelAtPeriodEnd',
  ]
  fieldKeys.forEach((key) => {
    if (payload[key] !== undefined) body[key] = payload[key]
  })
  const { data } = await apiClient.patch(`/circle/subscriptions/${id}`, body)
  return mapCircleSubscription(data)
}
