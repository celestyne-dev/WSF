import { useEffect, useState } from 'react'
import useStudioEditorSafety from '../../hooks/useStudioEditorSafety'
import PublishingActions from '../../components/cms/PublishingActions'
import { sameContent } from '../../utils/editorState'
import { useParams, useNavigate, Link } from 'react-router-dom'
import { toast } from 'react-toastify'
import { Eye, Archive, Trash2, X } from 'lucide-react'
import {
  fetchResourceBySlug,
  createResource,
  updateResource,
  deleteResource,
  uploadProtectedResourceFile,
} from '../../api/resources'
import { fetchAuthors, fetchTopics, fetchOrganizations } from '../../api/taxonomies'
import { RESERVED_SLUGS } from '../../constants/routes'
import AdminPageHeader from '../../components/cms/AdminPageHeader'
import StatusBadge from '../../components/cms/StatusBadge'
import MediaPicker from '../../components/cms/MediaPicker'
import GalleryEditor from '../../components/cms/GalleryEditor'
import ArticleBlockEditor from '../../components/cms/ArticleBlockEditor'
import MultiCurrencyPricingEditor from '../../components/cms/MultiCurrencyPricingEditor'
import EstimatedTimeFields from '../../components/cms/EstimatedTimeFields'
import { LEGACY_RESOURCE_TYPE_OPTIONS, RESOURCE_FORMAT_OPTIONS } from '../../constants/careerMetadata'
import { pricesToPayload, pricesToRows, validatePriceRows } from '../../utils/money'
import PageLoader from '../../components/ui/PageLoader'
import EmptyState from '../../components/ui/EmptyState'
import StudioField from '../../components/cms/StudioField'

function slugify(text) {
  return text
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9\s-]/g, '')
    .replace(/\s+/g, '-')
    .replace(/-+/g, '-')
}

const ACCESS_TYPES = [
  { value: 'direct_download', label: 'Direct download — open access' },
  { value: 'email_gate', label: 'Email-gated — capture details first' },
  { value: 'member_only', label: 'WSF account only' },
  { value: 'circle_only', label: 'WSF Circle members only' },
  { value: 'premium', label: 'Premium purchase — paid checkout' },
  { value: 'external_link', label: 'External link — hosted elsewhere' },
]
const FILE_FORMATS = ['PDF', 'DOCX', 'XLSX', 'PPTX', 'ZIP', 'Image', 'Video', 'Other']
// Soft client-side hint only — the backend is the real authority on
// which extensions/content a circle_only upload accepts.
const PROTECTED_FILE_ACCEPT = '.pdf,.docx,.xlsx,.pptx,.zip'

function formatFileSize(bytes) {
  if (!bytes) return '—'
  const units = ['B', 'KB', 'MB']
  let value = bytes
  let unit = 0
  while (value >= 1024 && unit < units.length - 1) {
    value /= 1024
    unit += 1
  }
  return `${value.toFixed(unit === 0 ? 0 : 1)} ${units[unit]}`
}

function TagInput({ value, onChange }) {
  const [draft, setDraft] = useState('')

  function commit() {
    const slug = slugify(draft)
    if (slug && !value.includes(slug)) onChange([...value, slug])
    setDraft('')
  }

  return (
    <div>
      <div className="flex flex-wrap gap-1.5">
        {value.map((tag) => (
          <span key={tag} className="inline-flex items-center gap-1 bg-taupe-100 px-2 py-1 text-xs text-charcoal-600">
            {tag}
            <button type="button" onClick={() => onChange(value.filter((t) => t !== tag))} aria-label={`Remove ${tag}`} className="hover:text-rose-600">
              <X size={11} />
            </button>
          </span>
        ))}
      </div>
      <div className="mt-1.5 flex gap-2">
        <input
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              e.preventDefault()
              commit()
            }
          }}
          placeholder="Add a tag and press Enter"
          aria-label="Add a tag"
          className="w-full border border-taupe-300 px-3 py-2 text-sm focus:border-burgundy-500 focus:outline-none"
        />
        <button type="button" onClick={commit} className="btn-secondary shrink-0 !px-3 !py-2 text-xs">
          Add
        </button>
      </div>
    </div>
  )
}

function blankForm() {
  return {
    name: '',
    slug: '',
    subtitle: '',
    shortDescription: '',
    description: [],
    coverMedia: null,
    images: [],
    type: 'Guide',
    topicSlugs: [],
    tagSlugs: [],
    authorSlug: '',
    authorName: '',
    price: '',
    currency: 'KES',
    // Checkout Phase 1: premium price rows (explicit per currency, no FX).
    prices: [{ currency: 'USD', amount: '', enabled: true }],
    accessType: 'direct_download',
    checkoutMode: '',
    circleAccessLevel: 'all_members',
    fileUrl: '',
    externalUrl: '',
    protectedFilePath: '',
    protectedOriginalFilename: '',
    fileFormat: '',
    fileSize: '',
    pageCount: '',
    estimatedTimeValue: '',
    estimatedTimeMaxValue: '',
    estimatedTimeUnit: '',
    sponsorSlug: '',
    sponsored: false,
    featured: false,
    status: 'draft',
    seoTitle: '',
    seoDescription: '',
    seoCanonical: '',
    seoOgMedia: null,
  }
}

function toForm(resource) {
  return {
    name: resource.name || '',
    slug: resource.slug || '',
    subtitle: resource.subtitle || '',
    shortDescription: resource.shortDescription || '',
    description: resource.description || [],
    coverMedia: resource.coverMedia || null,
    images: resource.images || [],
    type: resource.type || 'Guide',
    topicSlugs: resource.topicSlugs || [],
    tagSlugs: resource.tagSlugs || [],
    authorSlug: resource.authorSlug || '',
    authorName: resource.authorName || '',
    price: resource.price ?? '',
    currency: resource.currency || 'KES',
    prices: pricesToRows(resource.prices),
    accessType: resource.accessType || 'direct_download',
    // Only a premium resource has a real checkout mode (the server forces
    // "account" on every other type). Leaving it blank otherwise means a
    // switch to premium shows — and the server applies — the guest default
    // instead of carrying "account" over.
    checkoutMode: resource.accessType === 'premium' ? resource.checkoutMode || 'account' : '',
    circleAccessLevel: resource.circleAccessLevel || 'all_members',
    fileUrl: resource.fileUrl || '',
    externalUrl: resource.externalUrl || '',
    protectedFilePath: resource.protectedFilePath || '',
    protectedOriginalFilename: resource.protectedOriginalFilename || '',
    fileFormat: resource.fileFormat || '',
    fileSize: resource.fileSize ?? '',
    pageCount: resource.pageCount ?? '',
    estimatedTimeValue: resource.estimatedTimeValue ?? '',
    estimatedTimeMaxValue: resource.estimatedTimeMaxValue ?? '',
    estimatedTimeUnit: resource.estimatedTimeUnit || '',
    sponsorSlug: resource.sponsorSlug || '',
    sponsored: !!resource.sponsored,
    featured: !!resource.featured,
    status: resource.status || 'draft',
    seoTitle: resource.seo?.title || '',
    seoDescription: resource.seo?.description || '',
    seoCanonical: resource.seo?.canonical || '',
    seoOgMedia: resource.seo?.ogImageMediaId ? { id: resource.seo.ogImageMediaId } : null,
    downloadCount: resource.downloadCount || 0,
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

const Field = StudioField

export default function AdminResourceEditor() {
  const { id } = useParams()
  const navigate = useNavigate()
  const isNew = !id

  const [topics, setTopics] = useState([])
  const [authors, setAuthors] = useState([])
  const [organizations, setOrganizations] = useState([])
  const [form, setForm] = useState(undefined)
  const safety = useStudioEditorSafety({ type: 'resource', id, isNew, form, setForm })
  const [notFound, setNotFound] = useState(false)
  const [slugTouched, setSlugTouched] = useState(!isNew)
  const [errors, setErrors] = useState({})
  const [saving, setSaving] = useState(false)
  const [loadError, setLoadError] = useState(null)
  // Protected (circle_only) file upload — local/transient until a
  // successful upload sets the four form fields together; never
  // auto-saves the Resource and never re-uploads during Save.
  const [protectedFile, setProtectedFile] = useState(null)
  const [uploadingProtectedFile, setUploadingProtectedFile] = useState(false)
  const [protectedUploadError, setProtectedUploadError] = useState(null)

  useEffect(() => {
    let active = true
    Promise.all([
      fetchTopics(),
      fetchAuthors({ status: 'active', pageSize: 200 }),
      fetchOrganizations({ pageSize: 200 }),
      isNew ? Promise.resolve(null) : fetchResourceBySlug(id),
    ])
      .then(([topicList, authorRes, orgRes, existing]) => {
        if (!active) return
        setTopics(topicList)
        setAuthors(authorRes.items || authorRes)
        setOrganizations(orgRes.items || orgRes)
        if (isNew) {
          setForm(blankForm())
        } else if (existing) {
          setForm(safety.markLoaded(toForm(existing), existing.updatedAt))
        } else {
          setNotFound(true)
        }
      })
      .catch(() => active && setLoadError('Something went wrong loading the resource editor. Please try again.'))
    return () => {
      active = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, isNew])

  function updateField(field, value) {
    setForm((prev) => {
      const next = { ...prev, [field]: value }
      if (field === 'name' && !slugTouched) {
        next.slug = slugify(value)
      }
      // circleAccessLevel is meaningful only for circle_only — never let
      // a yearly_members choice survive a move to a different access
      // type (see backend/app/api/v1/resources.py's _apply_fields, which
      // normalizes this the same way server-side).
      if (field === 'accessType' && value !== 'circle_only') {
        next.circleAccessLevel = 'all_members'
      }
      return next
    })
  }

  function toggleTopic(slug) {
    setForm((prev) => ({
      ...prev,
      topicSlugs: prev.topicSlugs.includes(slug) ? prev.topicSlugs.filter((s) => s !== slug) : [...prev.topicSlugs, slug],
    }))
  }

  function handleProtectedFileChosen(e) {
    const file = e.target.files?.[0] || null
    setProtectedFile(file)
    setProtectedUploadError(null)
    e.target.value = '' // allow re-choosing the same filename later
  }

  function cancelProtectedFileChoice() {
    setProtectedFile(null)
    setProtectedUploadError(null)
  }

  async function handleUploadProtectedFile() {
    if (!protectedFile) return
    setUploadingProtectedFile(true)
    setProtectedUploadError(null)
    try {
      const result = await uploadProtectedResourceFile(protectedFile)
      // Set together, per the backend's own upload response — never
      // mix a new path with stale format/size from a previous file.
      setForm((prev) => ({
        ...prev,
        protectedFilePath: result.protectedFilePath,
        protectedOriginalFilename: result.protectedOriginalFilename,
        fileFormat: result.fileFormat,
        fileSize: result.fileSize,
      }))
      setProtectedFile(null)
    } catch (err) {
      setProtectedUploadError(
        err?.response?.data?.error?.message || err?.apiError?.message || 'Something went wrong uploading this file. Please try again.'
      )
    } finally {
      setUploadingProtectedFile(false)
    }
  }

  function handleRemoveProtectedFile() {
    setForm((prev) => ({ ...prev, protectedFilePath: '', protectedOriginalFilename: '', fileFormat: '', fileSize: '' }))
    setProtectedFile(null)
    setProtectedUploadError(null)
  }

  function validateSlug(slug) {
    if (!slug) return 'Slug is required.'
    if (RESERVED_SLUGS.includes(slug)) return `"${slug}" is a reserved system route and cannot be used as a resource slug.`
    return null
  }

  // A WSF-hosted resource file (protectedFilePath) now satisfies
  // direct_download/email_gate/member_only too, alongside the legacy
  // fileUrl/externalUrl — any one of the three is enough. circle_only
  // never satisfies this through fileUrl (a publicly-served /media/
  // path) or externalUrl (a permanent third-party link that could be
  // copied and reused outside Circle) — only protectedFilePath, served
  // exclusively through the short-lived download token, counts.
  // external_link needs its own externalUrl specifically. premium has
  // no requirement yet (purchasing isn't connected). Same rules the
  // backend's _validate_publish enforces.
  const needsFileOrExternalUrl =
    form &&
    (form.accessType === 'external_link'
      ? !form.externalUrl
      : ['direct_download', 'email_gate', 'member_only'].includes(form.accessType)
        ? !form.fileUrl && !form.externalUrl && !form.protectedFilePath
        : form.accessType === 'circle_only'
          ? !form.protectedFilePath
          : false)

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
    if (form.accessType === 'premium') {
      // Publishing a premium resource needs at least one enabled price
      // (the backend's _validate_publish enforces the same rule).
      const pricesError = validatePriceRows(form.prices, null, {
        requireEnabled: ['published', 'scheduled'].includes(nextStatus),
      })
      if (pricesError) {
        toast.error(pricesError)
        return
      }
    }
    if (!form.name) {
      toast.error('Add a resource name.')
      return
    }
    if ((nextStatus === 'published' || nextStatus === 'scheduled') && form.description.length === 0) {
      toast.error('Add a description before publishing.')
      return
    }
    if ((nextStatus === 'published' || nextStatus === 'scheduled') && needsFileOrExternalUrl) {
      toast.error(
        form.accessType === 'circle_only'
          ? 'Upload a resource file before publishing.'
          : form.accessType === 'external_link'
            ? 'Add an external URL before publishing.'
            : 'Upload a resource file, or add a file URL, before publishing.'
      )
      return
    }
    setErrors({})
    setSaving(true)

    const payload = {
      name: form.name,
      slug: form.slug,
      subtitle: form.subtitle || null,
      shortDescription: form.shortDescription || null,
      description: form.description,
      coverMedia: form.coverMedia,
      images: form.images,
      type: form.type,
      topicSlugs: form.topicSlugs,
      tagSlugs: form.tagSlugs,
      authorSlug: form.authorSlug || null,
      authorName: form.authorSlug ? null : form.authorName || null,
      // Legacy whole-unit price/currency passed through unchanged (no longer
      // edited); premium pricing is the `prices` rows.
      price: form.price,
      currency: form.currency,
      prices: pricesToPayload(form.prices),
      accessType: form.accessType,
      // Premium only; empty = server default (guest for a new premium resource).
      checkoutMode: form.accessType === 'premium' && form.checkoutMode ? form.checkoutMode : undefined,
      circleAccessLevel: form.accessType === 'circle_only' ? form.circleAccessLevel : 'all_members',
      fileUrl: form.fileUrl || null,
      externalUrl: form.externalUrl || null,
      protectedFilePath: form.protectedFilePath || null,
      protectedOriginalFilename: form.protectedOriginalFilename || null,
      fileFormat: form.fileFormat || null,
      fileSize: form.fileSize,
      pageCount: form.pageCount,
      estimatedTimeValue: form.estimatedTimeValue,
      estimatedTimeMaxValue: form.estimatedTimeMaxValue,
      estimatedTimeUnit: form.estimatedTimeUnit,
      sponsorSlug: form.sponsorSlug || null,
      sponsored: form.sponsored,
      featured: form.featured,
      status: nextStatus,
      seo: {
        title: form.seoTitle || null,
        description: form.seoDescription || null,
        canonical: form.seoCanonical || null,
        ogImageMediaId: form.seoOgMedia?.id || null,
      },
    }

    try {
      const saved = isNew ? await createResource(payload) : await updateResource(id, payload, safety.version)
      toast.success(`Resource ${nextStatus === 'published' ? 'published' : 'saved'} as ${nextStatus}.`)
      if (isNew) navigate(`/admin/resources/${saved.slug}`)
      else {
        const savedForm = safety.markSaved(toForm(saved), saved.updatedAt)
        setForm((cur) => (sameContent(cur, submitted) ? savedForm : { ...cur, status: savedForm.status }))
      }
    } catch (err) {
      safety.handleConflict(err) // keeps the edits; shows load-newer / keep-mine
      const message = err?.response?.data?.error?.message || err?.apiError?.message || 'Something went wrong saving this resource. Please try again.'
      toast.error(message)
    } finally {
      setSaving(false)
    }
  }

  async function handleDelete() {
    if (!window.confirm(`Delete ${form.name}? This can't be undone.`)) return
    try {
      await deleteResource(id)
      toast.success('Resource deleted.')
      navigate('/admin/resources')
    } catch (err) {
      const message = err?.response?.data?.error?.message || err?.apiError?.message || 'Something went wrong deleting this resource.'
      toast.error(message)
    }
  }

  if (loadError) return <EmptyState title="Couldn't load the resource editor" description={loadError} />
  if (notFound) return <EmptyState title="Resource not found" description="This resource may have been deleted or the URL is incorrect." />
  if (form === undefined) return <PageLoader />

  return (
    <div>
      {safety.ui}
      <AdminPageHeader
        title={isNew ? 'New Resource' : `Edit: ${form.name || 'Untitled'}`}
        description="Public URL: womenshapingfutures.org/resources/{slug}"
        actions={
          <>
            <StatusBadge status={form.status} />
            {!isNew && form.slug && form.status === 'published' && (
              <a href={`/resources/${form.slug}`} target="_blank" rel="noreferrer" className="btn-secondary !px-4 !py-2 text-xs">
                <Eye size={14} /> Preview
              </a>
            )}
          </>
        }
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="space-y-6">
          <Section title="Basic information">
            <Field label="Resource name">
              <input value={form.name} onChange={(e) => updateField('name', e.target.value)} className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
            </Field>
            <Field label="Slug" hint={`public URL: womenshapingfutures.org/resources/${form.slug || 'your-slug'}`}>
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
            <Field label="Subtitle" hint="optional — shown under the title on the detail page">
              <input value={form.subtitle} onChange={(e) => updateField('subtitle', e.target.value)} className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
            </Field>
            <Field label="Short description" hint="shown on resource cards and search results">
              <textarea rows={2} value={form.shortDescription} onChange={(e) => updateField('shortDescription', e.target.value)} className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
            </Field>
            <Field label="Format" hint="what kind of tool this is — shown on cards and used by the WSF Career Hub format filter">
              <select value={form.type} onChange={(e) => updateField('type', e.target.value)} className="w-full max-w-xs border border-taupe-300 px-3 py-2 text-sm">
                <optgroup label="Career Hub formats">
                  {RESOURCE_FORMAT_OPTIONS.map((t) => (
                    <option key={t.value} value={t.value}>
                      {t.label}
                    </option>
                  ))}
                </optgroup>
                <optgroup label="Older types">
                  {LEGACY_RESOURCE_TYPE_OPTIONS.map((t) => (
                    <option key={t.value} value={t.value}>
                      {t.label}
                    </option>
                  ))}
                </optgroup>
              </select>
            </Field>
            <EstimatedTimeFields form={form} updateField={updateField} />
          </Section>

          <Section title="Main content" description="Structure this however makes sense — What's included, Who it's for, Key benefits, How to use it — you decide the headings.">
            <ArticleBlockEditor blocks={form.description} onChange={(description) => updateField('description', description)} />
          </Section>

          <Section title="Media">
            <MediaPicker label="Cover image" aspect={3 / 4} value={form.coverMedia} onChange={(media) => updateField('coverMedia', media)} />
            <GalleryEditor value={form.images} onChange={(images) => updateField('images', images)} />
          </Section>

          <Section title="File / access" description="How a visitor actually gets this resource.">
            <Field label="Access type">
              <select value={form.accessType} onChange={(e) => updateField('accessType', e.target.value)} className="w-full border border-taupe-300 px-3 py-2 text-sm">
                {ACCESS_TYPES.map((a) => (
                  <option key={a.value} value={a.value}>
                    {a.label}
                  </option>
                ))}
              </select>
            </Field>
            {form.accessType === 'premium' && (
              <Field label="Checkout" hint="who can buy this — the server only allows guest checkout for premium resources">
                <select value={form.checkoutMode || 'guest'} onChange={(e) => updateField('checkoutMode', e.target.value)} className="w-full max-w-md border border-taupe-300 px-3 py-2 text-sm">
                  <option value="guest">Guest checkout allowed — buy with an email address, no account needed</option>
                  <option value="account">Account required — buyers sign in first</option>
                </select>
              </Field>
            )}
            {form.accessType === 'circle_only' && (
              <Field label="Circle availability" hint="who among active WSF Circle members can access this">
                <select
                  value={form.circleAccessLevel}
                  onChange={(e) => updateField('circleAccessLevel', e.target.value)}
                  className="w-full max-w-xs border border-taupe-300 px-3 py-2 text-sm"
                >
                  <option value="all_members">All active WSF Circle members</option>
                  <option value="yearly_members">Yearly WSF Circle members only</option>
                </select>
                <p className="mt-1.5 text-xs text-charcoal-600/70">
                  Choose Yearly only for annual-member bonus resources. Premium Resources are already included
                  with all active WSF Circle memberships.
                </p>
              </Field>
            )}
            {form.accessType === 'external_link' ? (
              <Field label="External URL">
                <input value={form.externalUrl} onChange={(e) => updateField('externalUrl', e.target.value)} placeholder="https://…" className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
              </Field>
            ) : (
              <>
                <Field
                  label="Resource file"
                  hint={
                    form.accessType === 'circle_only'
                      ? 'PDF, DOCX, XLSX, PPTX, or ZIP — delivered only after WSF Circle access is verified, never a public URL'
                      : 'PDF, DOCX, XLSX, PPTX, or ZIP — uploaded directly'
                  }
                >
                  {form.protectedFilePath && !protectedFile ? (
                    <div className="flex flex-wrap items-center justify-between gap-3 border border-taupe-300 bg-taupe-50 px-3 py-2.5">
                      <div className="min-w-0">
                        <p className="truncate text-sm text-charcoal">
                          {form.protectedOriginalFilename || 'Existing resource file (uploaded before this filename was tracked)'}
                        </p>
                        <p className="text-xs text-charcoal-600/70">
                          {form.fileFormat || 'Unknown format'} · {formatFileSize(form.fileSize)}
                        </p>
                      </div>
                      <div className="flex shrink-0 gap-2">
                        <label className="btn-secondary cursor-pointer !px-3 !py-1.5 text-xs">
                          Replace
                          <input type="file" accept={PROTECTED_FILE_ACCEPT} onChange={handleProtectedFileChosen} className="hidden" />
                        </label>
                        <button type="button" onClick={handleRemoveProtectedFile} className="btn-secondary !px-3 !py-1.5 text-xs text-rose-600">
                          Remove
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div className="space-y-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <label className="btn-secondary cursor-pointer !px-3 !py-2 text-xs">
                          Choose file
                          <input type="file" accept={PROTECTED_FILE_ACCEPT} onChange={handleProtectedFileChosen} className="hidden" />
                        </label>
                        {protectedFile && <span className="truncate text-xs text-charcoal-600">{protectedFile.name}</span>}
                        <button
                          type="button"
                          onClick={handleUploadProtectedFile}
                          disabled={!protectedFile || uploadingProtectedFile}
                          className="btn-primary !px-3 !py-2 text-xs disabled:opacity-60"
                        >
                          {uploadingProtectedFile ? 'Uploading…' : 'Upload'}
                        </button>
                        {form.protectedFilePath && (
                          <button type="button" onClick={cancelProtectedFileChoice} className="text-xs font-semibold text-charcoal-600 hover:underline">
                            Cancel
                          </button>
                        )}
                      </div>
                      {protectedUploadError && (
                        <p className="text-xs text-rose-600">
                          {protectedUploadError}{' '}
                          <button type="button" onClick={() => setProtectedUploadError(null)} className="font-semibold underline">
                            Dismiss
                          </button>
                        </p>
                      )}
                    </div>
                  )}
                </Field>

                {form.accessType === 'circle_only' ? (
                  <p className="text-xs text-charcoal-600/70">
                    Delivered only after WSF Circle access is verified — this resource never falls back to a public file URL or external link.
                  </p>
                ) : form.accessType === 'premium' ? (
                  <p className="text-xs text-charcoal-600/70">
                    Purchasing isn&rsquo;t available yet — the file can be prepared now and will be ready once checkout is connected.
                  </p>
                ) : (
                  <Field label="File URL instead" hint="optional — for an existing externally-hosted file, kept for backward compatibility">
                    <input value={form.fileUrl} onChange={(e) => updateField('fileUrl', e.target.value)} placeholder="https://…" className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
                  </Field>
                )}
              </>
            )}
            {needsFileOrExternalUrl && (
              <p className="text-xs text-rose-600">
                {form.accessType === 'circle_only'
                  ? 'A resource file must be uploaded before publishing.'
                  : form.accessType === 'external_link'
                    ? 'An external URL is required before publishing.'
                    : 'A resource file or a file URL is required before publishing.'}
              </p>
            )}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              {form.protectedFilePath ? (
                <>
                  <Field label="File format" hint="set automatically from the uploaded file">
                    <p className="px-3 py-2.5 text-sm text-charcoal-600">{form.fileFormat || '—'}</p>
                  </Field>
                  <Field label="File size" hint="set automatically from the uploaded file">
                    <p className="px-3 py-2.5 text-sm text-charcoal-600">{formatFileSize(form.fileSize)}</p>
                  </Field>
                </>
              ) : (
                <>
                  <Field label="File format" hint="optional">
                    <select value={form.fileFormat} onChange={(e) => updateField('fileFormat', e.target.value)} className="w-full border border-taupe-300 px-3 py-2 text-sm">
                      <option value="">— None —</option>
                      {FILE_FORMATS.map((f) => (
                        <option key={f} value={f}>
                          {f}
                        </option>
                      ))}
                    </select>
                  </Field>
                  <Field label="File size (bytes)" hint="optional">
                    <input type="number" min="0" value={form.fileSize} onChange={(e) => updateField('fileSize', e.target.value)} className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
                  </Field>
                </>
              )}
              <Field label="Page count" hint="optional">
                <input type="number" min="0" value={form.pageCount} onChange={(e) => updateField('pageCount', e.target.value)} className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
              </Field>
            </div>
          </Section>

          <Section title="Pricing">
            {form.accessType === 'premium' ? (
              <>
                <MultiCurrencyPricingEditor prices={form.prices} onChange={(prices) => updateField('prices', prices)} />
                <p className="text-xs text-charcoal-600/70">
                  Set each currency&apos;s price explicitly — no automatic exchange-rate conversion. A currency is only
                  offered at checkout when it&apos;s also enabled in Settings → Payments and supported by the payment
                  provider.
                </p>
              </>
            ) : form.accessType === 'circle_only' ? (
              <p className="text-xs text-charcoal-600/70">Price/currency aren&apos;t used for a Circle-only resource — WSF Circle membership pricing lives in the Circle Plan, not here.</p>
            ) : (
              <p className="text-xs text-charcoal-600/70">Only premium resources are sold. Switch the access type to Premium purchase to set prices.</p>
            )}
          </Section>

          <Section title="Classification">
            <Field label="Topics">
              <div className="flex flex-wrap gap-2">
                {topics.map((t) => (
                  <button
                    key={t.slug}
                    type="button"
                    onClick={() => toggleTopic(t.slug)}
                    className={`px-2.5 py-1 text-xs font-medium ${form.topicSlugs.includes(t.slug) ? 'bg-plum-600 text-ivory' : 'bg-taupe-100 text-charcoal-600'}`}
                  >
                    {t.name}
                  </button>
                ))}
              </div>
            </Field>
            <Field label="Tags">
              <TagInput value={form.tagSlugs} onChange={(tagSlugs) => updateField('tagSlugs', tagSlugs)} />
            </Field>
            <Field label="Author" hint="optional — links to an existing Author profile">
              <select
                value={form.authorSlug}
                onChange={(e) => updateField('authorSlug', e.target.value)}
                className="w-full border border-taupe-300 px-3 py-2 text-sm"
              >
                <option value="">— None —</option>
                {authors.map((a) => (
                  <option key={a.slug} value={a.slug}>
                    {a.name}
                  </option>
                ))}
              </select>
            </Field>
            {!form.authorSlug && (
              <Field label="Author name" hint="optional — freeform fallback when no Author profile is linked (e.g. 'WSF Editorial Team')">
                <input value={form.authorName} onChange={(e) => updateField('authorName', e.target.value)} className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
              </Field>
            )}
          </Section>

          <Section title="Promotion">
            <label className="flex items-center gap-2 text-sm text-charcoal-600">
              <input type="checkbox" checked={form.featured} onChange={(e) => updateField('featured', e.target.checked)} />
              Featured
            </label>
            <label className="flex items-center gap-2 text-sm text-charcoal-600">
              <input type="checkbox" checked={form.sponsored} onChange={(e) => updateField('sponsored', e.target.checked)} />
              Sponsored
            </label>
            {form.sponsored && (
              <Field label="Sponsor" hint="shown as a disclosure on the public resource page">
                <select value={form.sponsorSlug} onChange={(e) => updateField('sponsorSlug', e.target.value)} className="w-full max-w-sm border border-taupe-300 px-3 py-2 text-sm">
                  <option value="">— None —</option>
                  {organizations.map((o) => (
                    <option key={o.slug} value={o.slug}>
                      {o.name}
                    </option>
                  ))}
                </select>
              </Field>
            )}
          </Section>

          <Section title="SEO">
            <Field label="SEO title" hint="falls back to the resource name">
              <input value={form.seoTitle} onChange={(e) => updateField('seoTitle', e.target.value)} className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
            </Field>
            <Field label="Meta description" hint="falls back to the short description">
              <textarea rows={2} value={form.seoDescription} onChange={(e) => updateField('seoDescription', e.target.value)} className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
            </Field>
            <Field label="Canonical URL" hint="only set this if this resource is republished from elsewhere">
              <input value={form.seoCanonical} onChange={(e) => updateField('seoCanonical', e.target.value)} placeholder="https://…" className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
            </Field>
            <MediaPicker label="Social / OG image" aspect={1.91 / 1} value={form.seoOgMedia} onChange={(media) => updateField('seoOgMedia', media)} />
          </Section>
        </div>

        <div className="space-y-4">
          <div className="border border-taupe-200 bg-white p-5">
            <p className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">Publishing</p>

            <div className="mt-4 space-y-2">
              <PublishingActions isNew={isNew} savedStatus={safety.savedStatus} dirty={safety.dirty} saving={saving} disabled={saving || uploadingProtectedFile} onSave={handleSave} liveStatus="published" publishLabel="Publish" endAction={null} recordLabel="this resource" />
              {!isNew && form.status !== 'archived' && (
                <button type="button" onClick={() => handleSave('archived')} disabled={saving || uploadingProtectedFile} className="btn-secondary w-full !py-2 text-xs disabled:opacity-60">
                  <Archive size={13} /> Archive
                </button>
              )}
              {!isNew && (
                <button type="button" onClick={handleDelete} className="w-full py-2 text-xs font-semibold text-rose-600 hover:underline">
                  <Trash2 size={13} className="mr-1 inline" /> Delete resource
                </button>
              )}
            </div>
          </div>

          <div className="border border-taupe-200 bg-white p-5">
            <p className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">Downloads</p>
            <p className="mt-2 text-2xl font-semibold text-charcoal">{form.downloadCount ?? 0}</p>
            <p className="mt-1 text-xs text-charcoal-600/70">Total successful downloads / access grants for this resource.</p>
          </div>

          <Link to="/admin/resources" className="block text-center text-xs font-semibold text-charcoal-600 hover:text-burgundy-600">
            &larr; Back to all resources
          </Link>
        </div>
      </div>
    </div>
  )
}
