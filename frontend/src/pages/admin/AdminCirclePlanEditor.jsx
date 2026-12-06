import { useEffect, useState } from 'react'
import useStudioEditorSafety from '../../hooks/useStudioEditorSafety'
import PublishingActions from '../../components/cms/PublishingActions'
import { sameContent } from '../../utils/editorState'
import { useParams, useNavigate, Link } from 'react-router-dom'
import { toast } from 'react-toastify'
import { Eye, Archive, Trash2, Plus, X } from 'lucide-react'
import { fetchAdminCirclePlan, createCirclePlan, updateCirclePlan, deleteCirclePlan } from '../../api/circle'
import { RESERVED_SLUGS } from '../../constants/routes'
import AdminPageHeader from '../../components/cms/AdminPageHeader'
import StatusBadge from '../../components/cms/StatusBadge'
import ArticleBlockEditor from '../../components/cms/ArticleBlockEditor'
import MultiCurrencyPricingEditor from '../../components/cms/MultiCurrencyPricingEditor'
import { pricesToPayload, pricesToRows, validatePriceRows } from '../../utils/money'
import PageLoader from '../../components/ui/PageLoader'
import EmptyState from '../../components/ui/EmptyState'

function slugify(text) {
  return text
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9\s-]/g, '')
    .replace(/\s+/g, '-')
    .replace(/-+/g, '-')
}

const BILLING_INTERVALS = [
  { value: 'monthly', label: 'Monthly' },
  { value: 'yearly', label: 'Yearly' },
  { value: 'lifetime', label: 'Lifetime' },
]

function blankForm() {
  return {
    name: '',
    slug: '',
    shortDescription: '',
    description: [],
    billingInterval: 'monthly',
    // Checkout Phase 1: explicit multi-currency price rows (no FX). USD is
    // the global default, so a new plan starts with an empty USD row.
    prices: [{ currency: 'USD', amount: '', enabled: true }],
    status: 'draft',
    featured: false,
    displayOrder: 0,
    maxMembers: '',
    isFounding: false,
    checkoutUrl: '',
    manageBillingUrl: '',
    benefits: [],
    seoTitle: '',
    seoDescription: '',
  }
}

function toForm(plan) {
  return {
    name: plan.name || '',
    slug: plan.slug || '',
    shortDescription: plan.shortDescription || '',
    description: plan.description || [],
    billingInterval: plan.billingInterval || 'monthly',
    prices: pricesToRows(plan.prices),
    // Legacy primary currency (still required by the API); not edited.
    currency: plan.currency || '',
    status: plan.status || 'draft',
    featured: !!plan.featured,
    displayOrder: plan.displayOrder ?? 0,
    maxMembers: plan.maxMembers ?? '',
    isFounding: !!plan.isFounding,
    availability: plan.availability || null,
    checkoutUrl: plan.checkoutUrl || '',
    manageBillingUrl: plan.manageBillingUrl || '',
    benefits: plan.benefits || [],
    seoTitle: plan.seo?.title || '',
    seoDescription: plan.seo?.description || '',
  }
}

function Section({ title, description, children }) {
  return (
    <div className="border border-taupe-200 bg-white p-6">
      <p className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">{title}</p>
      {description && <p className="mt-0.5 text-xs text-charcoal-600/70">{description}</p>}
      <div className="mt-3 space-y-4">{children}</div>
    </div>
  )
}

function Field({ label, hint, children }) {
  return (
    <div>
      <label className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">
        {label} {hint && <span className="normal-case text-charcoal-600/60">— {hint}</span>}
      </label>
      <div className="mt-1.5">{children}</div>
    </div>
  )
}

export default function AdminCirclePlanEditor() {
  const { id: slug } = useParams()
  const navigate = useNavigate()
  const isNew = !slug

  // Lazy-initialized rather than set from an effect: a brand-new plan's
  // blank form has no async dependency, so it's known synchronously at
  // mount from the route (isNew is already correct at that point — see
  // AppRoutes.jsx's separate "circle/plans/new" vs "circle/plans/:id"
  // routes). Navigating new -> the newly created slug (see handleSave
  // below) re-renders this same mounted instance rather than remounting
  // it, so this initializer does not re-run then; the effect below picks
  // up that slug/isNew change and fetches the real record instead.
  const [form, setForm] = useState(() => (isNew ? blankForm() : undefined))
  const safety = useStudioEditorSafety({ type: 'circle-plan', id: slug, isNew, form, setForm })
  const [newBenefit, setNewBenefit] = useState('')
  const [notFound, setNotFound] = useState(false)
  const [slugTouched, setSlugTouched] = useState(!isNew)
  const [errors, setErrors] = useState({})
  const [saving, setSaving] = useState(false)
  const [loadError, setLoadError] = useState(null)

  useEffect(() => {
    if (isNew) return undefined
    let active = true
    fetchAdminCirclePlan(slug)
      .then((existing) => {
        if (!active) return
        if (existing) setForm(safety.markLoaded(toForm(existing)))
        else setNotFound(true)
      })
      .catch(() => active && setLoadError('Something went wrong loading this plan. Please try again.'))
    return () => {
      active = false
    }
      // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [slug, isNew])

  function updateField(field, value) {
    setForm((prev) => {
      const next = { ...prev, [field]: value }
      if (field === 'name' && !slugTouched) {
        next.slug = slugify(value)
      }
      return next
    })
  }

  function addBenefit() {
    if (!newBenefit.trim()) return
    setForm((prev) => ({ ...prev, benefits: [...prev.benefits, newBenefit.trim()] }))
    setNewBenefit('')
  }

  function removeBenefit(index) {
    setForm((prev) => ({ ...prev, benefits: prev.benefits.filter((_, i) => i !== index) }))
  }

  function validateSlug(value) {
    if (!value) return 'Slug is required.'
    if (RESERVED_SLUGS.includes(value)) return `"${value}" is a reserved system route and cannot be used as a plan slug.`
    return null
  }

  async function handleSave(nextStatus) {
    // Batch B4: no status = keep the saved one ("Save changes").
    nextStatus = nextStatus || safety.savedStatus || 'draft'
    const submitted = form
    const slugError = validateSlug(form.slug)
    if (slugError) {
      setErrors({ slug: slugError })
      toast.error(slugError)
      return
    }
    if (!form.name) {
      toast.error('Add a plan name.')
      return
    }
    // An active plan that lists prices must have at least one enabled
    // (an active plan with NO prices is allowed: not sold online).
    const pricesError = validatePriceRows(form.prices, null, {
      requireEnabled: nextStatus === 'active' && form.prices.length > 0,
    })
    if (pricesError) {
      toast.error(pricesError)
      return
    }
    setErrors({})
    setSaving(true)

    const payload = {
      name: form.name,
      slug: form.slug,
      shortDescription: form.shortDescription || null,
      description: form.description,
      billingInterval: form.billingInterval,
      prices: pricesToPayload(form.prices),
      // The API still requires the plan's legacy primary currency: keep the
      // stored one, else use the first price's currency (or USD).
      currency: form.currency || form.prices[0]?.currency || 'USD',
      status: nextStatus,
      featured: form.featured,
      displayOrder: form.displayOrder,
      // Optional seat limit: blank = unlimited. Founding only on Lifetime.
      maxMembers: form.maxMembers === '' || form.maxMembers == null ? null : Number(form.maxMembers),
      isFounding: form.billingInterval === 'lifetime' ? !!form.isFounding : false,
      checkoutUrl: form.checkoutUrl || null,
      // Lifetime has no recurring billing to manage (the API rejects one).
      manageBillingUrl: form.billingInterval === 'lifetime' ? null : form.manageBillingUrl || null,
      benefits: form.benefits,
      seo: {
        title: form.seoTitle || null,
        description: form.seoDescription || null,
      },
    }

    try {
      const saved = isNew ? await createCirclePlan(payload) : await updateCirclePlan(slug, payload)
      toast.success(`Plan ${nextStatus === 'active' ? 'published' : 'saved'} as ${nextStatus}.`)
      if (isNew) navigate(`/admin/circle/plans/${saved.slug}`)
      else {
        const savedForm = safety.markSaved(toForm(saved))
        setForm((cur) => (sameContent(cur, submitted) ? savedForm : { ...cur, status: savedForm.status }))
      }
    } catch (err) {
      const message = err?.response?.data?.error?.message || err?.apiError?.message || 'Something went wrong saving this plan. Please try again.'
      toast.error(message)
    } finally {
      setSaving(false)
    }
  }

  async function handleDelete() {
    if (!window.confirm(`Delete ${form.name}? This can't be undone.`)) return
    try {
      await deleteCirclePlan(slug)
      toast.success('Plan deleted.')
      navigate('/admin/circle/plans')
    } catch (err) {
      const message = err?.response?.data?.error?.message || err?.apiError?.message || 'Something went wrong deleting this plan.'
      toast.error(message)
    }
  }

  if (loadError) return <EmptyState title="Couldn't load the plan editor" description={loadError} />
  if (notFound) return <EmptyState title="Plan not found" description="This plan may have been deleted or the URL is incorrect." />
  if (form === undefined) return <PageLoader />

  return (
    <div>
      {safety.ui}
      <AdminPageHeader
        title={isNew ? 'New WSF Circle Plan' : `Edit: ${form.name || 'Untitled'}`}
        description="Shown on the public /circle page when active."
        actions={
          <>
            <StatusBadge status={form.status} />
            {!isNew && form.status === 'active' && (
              <a href="/circle" target="_blank" rel="noreferrer" className="btn-secondary !px-4 !py-2 text-xs">
                <Eye size={14} /> Preview
              </a>
            )}
          </>
        }
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="space-y-6">
          <Section title="Basic information">
            <Field label="Plan name">
              <input value={form.name} onChange={(e) => updateField('name', e.target.value)} className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
            </Field>
            <Field label="Slug" hint={`public URL references: ${form.slug || 'your-slug'}`}>
              <input
                value={form.slug}
                onChange={(e) => {
                  setSlugTouched(true)
                  updateField('slug', slugify(e.target.value))
                }}
                className={`w-full border px-3 py-2.5 text-sm focus:outline-none ${errors.slug ? 'border-rose-500' : 'border-taupe-300 focus:border-burgundy-500'}`}
              />
              {errors.slug && <p className="mt-1 text-xs text-rose-600">{errors.slug}</p>}
            </Field>
            <Field label="Short description" hint="shown on the plan card">
              <textarea rows={2} value={form.shortDescription} onChange={(e) => updateField('shortDescription', e.target.value)} className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
            </Field>
          </Section>

          <Section title="Description" description="Optional — structure the content however makes sense.">
            <ArticleBlockEditor blocks={form.description} onChange={(description) => updateField('description', description)} />
          </Section>

          <Section title="Benefits" description="Short, broad lines — never a specific claim about a feature that doesn't exist yet.">
            {form.billingInterval === 'yearly' && (
              <p className="text-xs text-charcoal-600/70">
                For yearly plans, list genuine annual-only benefits here, such as the Yearly Member Resource Vault,
                quarterly reset packs and planning tools.
              </p>
            )}
            {form.billingInterval === 'lifetime' && (
              <p className="text-xs text-charcoal-600/70">
                Lifetime members get every Yearly benefit. Describe it as lifetime access to WSF Circle membership
                benefits — never as everything WSF offers (separately sold programmes, coaching, events and products
                are not included).
              </p>
            )}
            <div className="space-y-2">
              {form.benefits.map((b, i) => (
                <div key={i} className="flex items-center justify-between border border-taupe-200 px-3 py-2 text-sm">
                  <span>{b}</span>
                  <button type="button" onClick={() => removeBenefit(i)} className="text-charcoal-600/60 hover:text-rose-600" aria-label="Remove">
                    <X size={15} />
                  </button>
                </div>
              ))}
            </div>
            <div className="flex gap-2">
              <input
                value={newBenefit}
                onChange={(e) => setNewBenefit(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') {
                    e.preventDefault()
                    addBenefit()
                  }
                }}
                placeholder="Add a benefit…"
                className="flex-1 border border-taupe-300 px-3 py-2 text-sm focus:border-burgundy-500 focus:outline-none"
              />
              <button type="button" onClick={addBenefit} className="btn-secondary !px-3 !py-2 text-xs">
                <Plus size={13} /> Add
              </button>
            </div>
          </Section>

          <Section title="Pricing">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <Field label="Billing interval">
                <select value={form.billingInterval} onChange={(e) => updateField('billingInterval', e.target.value)} className="w-full border border-taupe-300 px-3 py-2 text-sm">
                  {BILLING_INTERVALS.map((b) => (
                    <option key={b.value} value={b.value}>
                      {b.label}
                    </option>
                  ))}
                </select>
              </Field>
            </div>
            {form.billingInterval === 'lifetime' && (
              <p className="border-l-2 border-plum-600 pl-3 text-xs text-charcoal-600">
                Lifetime uses a one-time secure checkout: members pay once, with no renewal date and no recurring
                billing. Set the one-time price for each currency below.
              </p>
            )}
            <MultiCurrencyPricingEditor prices={form.prices} onChange={(prices) => updateField('prices', prices)} />
            <p className="text-xs text-charcoal-600/70">
              Set each currency&apos;s price explicitly — there is no automatic exchange-rate conversion. Buyers choose
              among the enabled prices; a currency is only offered at checkout when it&apos;s also enabled in Settings →
              Payments and supported by the payment provider.
            </p>
          </Section>

          <Section
            title="Checkout / billing"
            description="Paystack powers checkout for every plan automatically — members always see a working 'Pay securely' button on /circle regardless of this section. Checkout URL is optional: it only adds a secondary 'alternate secure checkout' link for members who prefer a different payment method."
          >
            <Field label="Alternate checkout URL" hint="optional — external secure checkout — https:// only">
              <input value={form.checkoutUrl} onChange={(e) => updateField('checkoutUrl', e.target.value)} placeholder="https://…" className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
            </Field>
            {form.billingInterval !== 'lifetime' && (
              <Field label="Manage billing URL" hint="optional — a future payment provider's customer portal">
                <input value={form.manageBillingUrl} onChange={(e) => updateField('manageBillingUrl', e.target.value)} placeholder="https://…" className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
              </Field>
            )}
          </Section>

          <Section title="SEO">
            <Field label="SEO title" hint="falls back to the plan name">
              <input value={form.seoTitle} onChange={(e) => updateField('seoTitle', e.target.value)} className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
            </Field>
            <Field label="Meta description" hint="falls back to the short description">
              <textarea rows={2} value={form.seoDescription} onChange={(e) => updateField('seoDescription', e.target.value)} className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
            </Field>
          </Section>
        </div>

        <div className="space-y-4">
          <div className="border border-taupe-200 bg-white p-5">
            <p className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">Publishing</p>

            <div className="mt-4 space-y-2">
              <PublishingActions isNew={isNew} savedStatus={safety.savedStatus} dirty={safety.dirty} saving={saving} onSave={handleSave} liveStatus="active" publishLabel="Publish" endAction={null} recordLabel="this plan" />
              {!isNew && form.status !== 'archived' && (
                <button type="button" onClick={() => handleSave('archived')} disabled={saving} className="btn-secondary w-full !py-2 text-xs disabled:opacity-60">
                  <Archive size={13} /> Archive
                </button>
              )}
              {!isNew && (
                <button type="button" onClick={handleDelete} className="w-full py-2 text-xs font-semibold text-rose-600 hover:underline">
                  <Trash2 size={13} className="mr-1 inline" /> Delete plan
                </button>
              )}
            </div>
          </div>

          <div className="border border-taupe-200 bg-white p-5">
            <p className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">Featured</p>
            <p className="mt-1 text-xs text-charcoal-600/70">Highlights this plan on the public /circle page.</p>
            <label className="mt-3 flex items-center gap-2 text-sm text-charcoal-600">
              <input type="checkbox" checked={form.featured} onChange={(e) => updateField('featured', e.target.checked)} />
              Featured
            </label>
          </div>

          <div className="border border-taupe-200 bg-white p-5">
            <p className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">Display order</p>
            <input
              type="number"
              value={form.displayOrder}
              onChange={(e) => updateField('displayOrder', Number(e.target.value))}
              className="mt-2 w-full border border-taupe-300 px-3 py-2 text-sm focus:border-burgundy-500 focus:outline-none"
            />
          </div>

          <div className="border border-taupe-200 bg-white p-5">
            <p className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">Member limit</p>
            <p className="mt-1 text-xs text-charcoal-600/70">
              Optional. Leave blank for unlimited. A place is used by every current membership on this plan; revoked,
              cancelled or expired memberships free their place. Checkout and activation both enforce the limit.
            </p>
            <input
              type="number"
              min="1"
              value={form.maxMembers}
              onChange={(e) => updateField('maxMembers', e.target.value)}
              placeholder="Unlimited"
              className="mt-2 w-full border border-taupe-300 px-3 py-2 text-sm focus:border-burgundy-500 focus:outline-none"
            />
            {form.availability?.limited && (
              <p className="mt-2 text-xs text-charcoal-600">
                {form.availability.remaining} of {form.availability.maxMembers} places remaining
              </p>
            )}
            {form.billingInterval === 'lifetime' && (
              <label className="mt-3 flex items-center gap-2 text-sm text-charcoal-600">
                <input type="checkbox" checked={form.isFounding} onChange={(e) => updateField('isFounding', e.target.checked)} />
                Founding Lifetime offer
              </label>
            )}
            {form.billingInterval === 'lifetime' && (
              <p className="mt-1 text-xs text-charcoal-600/70">
                Members who join this plan keep “Founding Lifetime Member” status even if the plan is renamed later.
              </p>
            )}
          </div>

          <Link to="/admin/circle/plans" className="block text-center text-xs font-semibold text-charcoal-600 hover:text-burgundy-600">
            &larr; Back to all plans
          </Link>
        </div>
      </div>
    </div>
  )
}
