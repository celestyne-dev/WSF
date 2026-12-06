import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { blockLimitProblems, describeLimitProblems } from '../../utils/contentLimits'
import { useParams, useNavigate, Link } from 'react-router-dom'
import { useSelector } from 'react-redux'
import { toast } from 'react-toastify'
import { Save, Eye, ShieldCheck, CheckCircle2 } from 'lucide-react'
import PolicyReviewPanel from '../../components/cms/PolicyReviewPanel'
import { fetchPageAdmin, createPage, updatePage, setPageStatus, markPageReviewed, deletePage, fetchPageRevisions } from '../../api/pages'
import { RESERVED_SLUGS } from '../../constants/routes'
import AdminPageHeader from '../../components/cms/AdminPageHeader'
import StatusBadge from '../../components/cms/StatusBadge'
import MediaPicker from '../../components/cms/MediaPicker'
import ArticleBlockEditor from '../../components/cms/ArticleBlockEditor'
import MarkdownImportExport from '../../components/cms/MarkdownImportExport'
import EditorSaveStatus from '../../components/cms/EditorSaveStatus'
import UnsavedChangesDialog from '../../components/cms/UnsavedChangesDialog'
import PageRevisionPanel from '../../components/cms/PageRevisionPanel'
import { revisionToForm } from '../../utils/pageRevisions'
import PageLoader from '../../components/ui/PageLoader'
import EmptyState from '../../components/ui/EmptyState'
import useUnsavedChangesGuard from '../../hooks/useUnsavedChangesGuard'
import { formatDate } from '../../utils/format'
import { sameContent, wordCountOfBlocks } from '../../utils/editorState'
import { clearDraft, draftKey, loadDraft, saveDraft } from '../../utils/editorDrafts'
import { describeSaveError } from '../../utils/editorErrors'

function slugify(text) {
  return text
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9\s-]/g, '')
    .replace(/\s+/g, '-')
    .replace(/-+/g, '-')
}

// Server limits (backend/app/schemas/page.py): shown before saving.
const LIMITS = { title: 200, internalName: 200, slug: 140 }
const SEO_DESCRIPTION_GUIDE = 160

// The editable draft. Publication status is NOT part of it: it only changes
// through the explicit Publish / Switch to draft actions, so saving text can
// never take a live policy offline by accident.
function blankForm() {
  return {
    title: '',
    slug: '',
    internalName: '',
    subtitle: '',
    content: [],
    heroMedia: null,
    effectiveDate: '',
    seoTitle: '',
    seoDescription: '',
    seoCanonical: '',
    seoOgMedia: null,
  }
}

function toForm(page) {
  return {
    title: page.title || '',
    slug: page.slug || '',
    internalName: page.internalName || '',
    subtitle: page.subtitle || '',
    content: page.content || [],
    heroMedia: page.heroMediaId ? { ...page.heroMedia, id: page.heroMediaId } : null,
    effectiveDate: page.effectiveDate || '',
    seoTitle: page.seo?.title || '',
    seoDescription: page.seo?.description || '',
    seoCanonical: page.seo?.canonical || '',
    seoOgMedia: page.seo?.ogImageMediaId ? { id: page.seo.ogImageMediaId } : null,
  }
}

// What decides "unsaved": the values that are saved, not display-only
// details of media objects (only the media id is persisted).
function comparable(form) {
  if (!form) return null
  return { ...form, heroMedia: form.heroMedia?.id || null, seoOgMedia: form.seoOgMedia?.id || null }
}

function Section({ title, description, children, aside }) {
  return (
    <div className="border border-taupe-200 bg-white p-6">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <p className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">{title}</p>
        {aside}
      </div>
      {description && <p className="mt-0.5 text-xs text-charcoal-600/70">{description}</p>}
      <div className="mt-3 space-y-4">{children}</div>
    </div>
  )
}

function Field({ label, hint, htmlFor, counter, children }) {
  return (
    <div>
      <div className="flex items-baseline justify-between gap-2">
        <label htmlFor={htmlFor} className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">
          {label} {hint && <span className="normal-case text-charcoal-600/60">— {hint}</span>}
        </label>
        {counter}
      </div>
      <div className="mt-1.5">{children}</div>
    </div>
  )
}

function Counter({ value, max, soft = false }) {
  const over = value > max
  return (
    <span className={`text-[11px] ${over ? (soft ? 'text-amber-700' : 'font-semibold text-rose-600') : 'text-charcoal-600/70'}`} aria-live="polite">
      {value}/{max}{over && soft ? ' (longer than search engines show)' : ''}
    </span>
  )
}

const inputClass = 'w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none'

export default function AdminPageEditor() {
  const { id } = useParams()
  const navigate = useNavigate()
  const userId = useSelector((s) => s.auth.user?.id)
  const isNew = !id

  const [page, setPage] = useState(null) // last server representation
  const [form, setForm] = useState(undefined) // the editable draft
  const [baseline, setBaseline] = useState(undefined) // the draft as last saved
  const [notFound, setNotFound] = useState(false)
  const [slugTouched, setSlugTouched] = useState(!isNew)
  const [errors, setErrors] = useState({})
  const [saving, setSaving] = useState(false)
  const [saveError, setSaveError] = useState(null)
  const [conflict, setConflict] = useState(null)
  const [recovery, setRecovery] = useState(null)
  const [recovered, setRecovered] = useState(false)
  const [lastSavedAt, setLastSavedAt] = useState(null)
  const [storageFailed, setStorageFailed] = useState(false)
  const [loadError, setLoadError] = useState(null)
  const [revisions, setRevisions] = useState([])
  const [reviewing, setReviewing] = useState(false)
  const [pendingNav, setPendingNav] = useState(null)
  const [loadedRevision, setLoadedRevision] = useState(null)
  const busyRef = useRef(false)
  const formRef = useRef(form)
  useEffect(() => {
    formRef.current = form
  })

  const key = useMemo(() => draftKey(userId, 'page', id), [userId, id])
  const dirty = form !== undefined && baseline !== undefined && !sameContent(comparable(form), comparable(baseline))

  const loadPage = useCallback(async ({ offerRecovery }) => {
    const existing = await fetchPageAdmin(id)
    if (!existing) {
      setNotFound(true)
      return
    }
    const loaded = toForm(existing)
    setPage(existing)
    setBaseline(loaded)
    setForm(loaded)
    setLastSavedAt(existing.updatedAt)
    if (offerRecovery) {
      const draft = loadDraft(key)
      if (draft && !sameContent(comparable(draft.form), comparable(loaded))) {
        setRecovery({ ...draft, newerOnServer: !!draft.baseVersion && draft.baseVersion !== existing.updatedAt })
      }
    }
  }, [id, key])

  useEffect(() => {
    let active = true
    if (isNew) {
      const draft = loadDraft(key)
      setBaseline(blankForm())
      setForm(blankForm())
      if (draft && !sameContent(comparable(draft.form), comparable(blankForm()))) setRecovery({ ...draft, newerOnServer: false })
      return undefined
    }
    loadPage({ offerRecovery: true }).catch((err) => {
      if (!active) return
      if (err?.response?.status === 404) setNotFound(true)
      else setLoadError('Something went wrong loading the page editor. Please try again.')
    })
    fetchPageRevisions(id)
      .then((res) => active && setRevisions(res))
      .catch(() => {})
    return () => {
      active = false
    }
  }, [id, isNew, key, loadPage])

  // Per-tab safety copy of unsaved work (utils/editorDrafts.js). Not written
  // while a recovery offer is still open, so the old copy isn't replaced
  // before the editor chose what to do with it.
  useEffect(() => {
    if (form === undefined || recovery) return undefined
    if (!dirty) {
      clearDraft(key)
      return undefined
    }
    const t = setTimeout(() => setStorageFailed(!saveDraft(key, form, page?.updatedAt)), 400)
    return () => clearTimeout(t)
  }, [form, dirty, key, page?.updatedAt, recovery])

  useUnsavedChangesGuard(dirty, (href) => setPendingNav(href))

  const isSystem = page?.isSystem

  function updateField(field, value) {
    setRecovered(false)
    setForm((prev) => {
      const next = { ...prev, [field]: value }
      if (field === 'title' && !slugTouched && !isSystem) {
        next.slug = slugify(value)
      }
      return next
    })
  }

  function validate(current) {
    const found = {}
    if (!current.title.trim()) found.title = 'A title is required.'
    if (current.title.length > LIMITS.title) found.title = `Keep the title to ${LIMITS.title} characters (now ${current.title.length}).`
    if (current.internalName.length > LIMITS.internalName) found.internalName = `Keep the internal name to ${LIMITS.internalName} characters.`
    if (!isSystem) {
      if (!current.slug) found.slug = 'Slug is required.'
      else if (current.slug.length > LIMITS.slug) found.slug = `Keep the slug to ${LIMITS.slug} characters.`
      else if (RESERVED_SLUGS.includes(current.slug)) found.slug = `"${current.slug}" is a reserved system route and cannot be used as a page slug.`
    }
    return found
  }

  function buildPayload(current) {
    const payload = {
      title: current.title,
      internalName: current.internalName || null,
      subtitle: current.subtitle || null,
      content: current.content,
      heroMediaId: current.heroMedia?.id || null,
      effectiveDate: current.effectiveDate || null,
      seo: {
        title: current.seoTitle || null,
        description: current.seoDescription || null,
        canonical: current.seoCanonical || null,
        ogImageMediaId: current.seoOgMedia?.id || null,
      },
    }
    if (!isSystem) payload.slug = current.slug
    return payload
  }

  // The server answered for `submitted`: it becomes the saved baseline; the
  // editor only takes the server's copy if nothing was typed meanwhile, so a
  // slow response never overwrites newer edits.
  function applySaved(saved, submitted) {
    const savedForm = toForm(saved)
    setPage(saved)
    setBaseline(savedForm)
    setForm((current) => (sameContent(comparable(current), comparable(submitted)) ? savedForm : current))
    setLastSavedAt(saved.updatedAt || new Date().toISOString())
  }

  function reportError(err, what) {
    const info = describeSaveError(err, what)
    if (info.conflict) setConflict(info.conflict)
    setSaveError(info.message)
    if (info.fieldErrors) setErrors(info.fieldErrors)
    toast.error(info.message)
  }

  // mode: 'save' keeps the current status, 'publish' / 'draft' change it.
  async function persist(mode, { overwrite = false } = {}) {
    if (busyRef.current) return false
    const submitted = formRef.current
    const found = validate(submitted)
    setErrors(found)
    if (Object.keys(found).length) {
      toast.error(Object.values(found)[0])
      return false
    }
    const limitMessage = describeLimitProblems(blockLimitProblems(submitted.content), 'Content')
    if (limitMessage) {
      setSaveError(limitMessage)
      toast.error(limitMessage)
      return false
    }
    busyRef.current = true
    setSaving(true)
    setSaveError(null)
    try {
      if (isNew) {
        let created
        try {
          created = await createPage({ ...buildPayload(submitted), status: mode === 'publish' ? 'published' : 'draft' })
        } catch (err) {
          reportError(err, 'saving this page')
          return false
        }
        clearDraft(key)
        setBaseline(submitted)
        toast.success(`Page ${mode === 'publish' ? 'published' : 'saved as a draft'}.`)
        navigate(`/admin/pages/${created.id}`, { replace: true })
        return true
      }
      let current = page
      const version = overwrite && conflict ? conflict.currentUpdatedAt : page.updatedAt
      if (!sameContent(comparable(submitted), comparable(baseline)) || overwrite) {
        try {
          current = await updatePage(id, buildPayload(submitted), version)
        } catch (err) {
          reportError(err, 'saving this page')
          return false
        }
        setConflict(null)
        applySaved(current, submitted)
      }
      const target = mode === 'publish' ? 'published' : mode === 'draft' ? 'draft' : null
      if (target && target !== current.status) {
        try {
          const changed = await setPageStatus(id, target, current.updatedAt)
          setPage(changed)
          setLastSavedAt(changed.updatedAt)
        } catch (err) {
          const info = describeSaveError(err, target === 'published' ? 'publishing' : 'switching to draft')
          const message = current !== page
            ? `Your changes were saved, but ${target === 'published' ? 'the page was not published' : 'the page is still published'}: ${info.message}`
            : info.message
          setSaveError(message)
          toast.error(message)
          return false
        }
      }
      fetchPageRevisions(id).then(setRevisions).catch(() => {})
      toast.success(target === 'published' ? 'Saved and published.' : target === 'draft' ? 'Saved; the page is now a draft (offline).' : 'Changes saved.')
      return true
    } finally {
      busyRef.current = false
      setSaving(false)
    }
  }

  async function handleMarkReviewed() {
    if (dirty || busyRef.current) return
    busyRef.current = true
    setReviewing(true)
    try {
      const reviewed = await markPageReviewed(id, null, page.updatedAt)
      // Metadata only: the draft and the saved baseline are untouched.
      setPage((prev) => ({ ...prev, lastReviewedAt: reviewed.lastReviewedAt, lastReviewedBy: reviewed.lastReviewedBy, updatedAt: reviewed.updatedAt }))
      toast.success('Marked as reviewed.')
    } catch (err) {
      reportError(err, 'marking this page as reviewed')
    } finally {
      busyRef.current = false
      setReviewing(false)
    }
  }

  async function loadNewerVersion() {
    if (!window.confirm('Load the newer saved version? Your unsaved changes in this editor will be discarded.')) return
    clearDraft(key)
    setConflict(null)
    setSaveError(null)
    await loadPage({ offerRecovery: false })
    fetchPageRevisions(id).then(setRevisions).catch(() => {})
  }

  async function overwriteNewer() {
    if (!window.confirm('Replace the newer saved version with yours? The newer version stays in the revision history.')) return
    await persist('save', { overwrite: true })
  }

  function restoreDraft() {
    setForm(recovery.form)
    setRecovery(null)
    setRecovered(true)
  }

  function discardDraft() {
    clearDraft(key)
    setRecovery(null)
  }

  async function handleDelete() {
    if (!window.confirm(`Delete "${form.title}"? This can't be undone.`)) return
    try {
      await deletePage(id)
      clearDraft(key)
      setBaseline(form)
      toast.success('Page deleted.')
      navigate('/admin/pages')
    } catch (err) {
      toast.error(err?.response?.data?.error?.message || "This page is protected and can't be deleted.")
    }
  }

  async function switchToDraft() {
    if (!window.confirm(isSystem
      ? 'Take this page offline? Visitors will get “not available” until you publish it again.'
      : 'Unpublish this page? It will no longer be visible on the site.')) return
    await persist('draft')
  }

  if (loadError) return <EmptyState title="Couldn't load the page editor" description={loadError} />
  if (notFound) return <EmptyState title="Page not found" description="This page may have been deleted or the URL is incorrect." />
  if (form === undefined) return <PageLoader />

  const status = page?.status || 'draft'
  const saveState = saving ? 'saving' : conflict ? 'conflict' : saveError ? 'failed' : recovered && dirty ? 'recovered' : dirty ? 'dirty' : 'saved'
  const blocks = form.content || []
  const words = wordCountOfBlocks(blocks)

  return (
    <div>
      <AdminPageHeader
        title={isNew ? 'New Page' : `Edit: ${form.title || 'Untitled'}`}
        description={isSystem ? `Public URL: womenshapingfutures.org/${form.slug} — fixed, can't be changed` : `Public URL: womenshapingfutures.org/${form.slug || 'your-slug'}`}
        actions={
          <>
            {isSystem && (
              <span className="inline-flex items-center gap-1 border border-burgundy-200 bg-burgundy-50 px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wide text-burgundy-700">
                <ShieldCheck size={12} /> System page
              </span>
            )}
            <StatusBadge status={status} />
            {!isNew && status === 'published' && (
              <a href={`/${form.slug}`} target="_blank" rel="noreferrer" className="btn-secondary !px-4 !py-2 text-xs">
                <Eye size={14} /> View live
              </a>
            )}
          </>
        }
      />

      {recovery && (
        <div role="alert" className="mb-6 border border-amber-300 bg-amber-50 p-4 text-sm text-charcoal">
          <p className="font-semibold">Unsaved changes from {new Date(recovery.savedAt).toLocaleString()} were kept in this browser tab.</p>
          <p className="mt-1 text-charcoal-600">
            {recovery.newerOnServer
              ? 'This page has been saved since then, so your copy is older than the saved page. Restoring it puts your older copy in the editor; nothing is saved until you press Save.'
              : 'They were never saved to WSF. Restore them to continue, or discard them.'}
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            <button type="button" onClick={restoreDraft} className="btn-primary !px-4 !py-2 text-xs">Restore my unsaved changes</button>
            <button type="button" onClick={discardDraft} className="btn-secondary !px-4 !py-2 text-xs">Discard them</button>
          </div>
        </div>
      )}

      {conflict && (
        <div role="alert" className="mb-6 border border-rose-300 bg-rose-50 p-4 text-sm text-charcoal">
          <p className="font-semibold">This page was saved by {conflict.updatedBy || 'someone else'} (or in another tab) after you opened it.</p>
          <p className="mt-1 text-charcoal-600">Your version is still here in the editor and has NOT been saved. Choose what to do:</p>
          <div className="mt-3 flex flex-wrap gap-2">
            <button type="button" onClick={loadNewerVersion} className="btn-secondary !px-4 !py-2 text-xs">Load the newer version (discard mine)</button>
            <button type="button" onClick={overwriteNewer} className="btn-secondary !px-4 !py-2 text-xs">Keep mine and replace theirs</button>
            {status === 'published' && <a href={`/${form.slug}`} target="_blank" rel="noreferrer" className="self-center text-xs font-semibold text-burgundy-600 hover:underline">See the live version</a>}
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="space-y-6">
          <Section title="Basic information">
            <Field label="Title" htmlFor="page-title" counter={<Counter value={form.title.length} max={LIMITS.title} />}>
              <input id="page-title" value={form.title} onChange={(e) => updateField('title', e.target.value)} className={`${inputClass} ${errors.title ? 'border-rose-500' : ''}`} aria-invalid={!!errors.title} />
              {errors.title && <p className="mt-1 text-xs text-rose-600">{errors.title}</p>}
            </Field>
            <Field
              label="Slug"
              htmlFor="page-slug"
              hint={isSystem ? "fixed to this page's route" : `public URL: womenshapingfutures.org/${form.slug || 'your-slug'}`}
              counter={!isSystem && <Counter value={form.slug.length} max={LIMITS.slug} />}
            >
              <input
                id="page-slug"
                value={form.slug}
                disabled={isSystem}
                onChange={(e) => {
                  setSlugTouched(true)
                  updateField('slug', slugify(e.target.value))
                }}
                aria-invalid={!!errors.slug}
                className={`w-full border px-3 py-2.5 text-sm focus:outline-none ${isSystem ? 'bg-taupe-100 text-charcoal-600/70' : errors.slug ? 'border-rose-500' : 'border-taupe-300 focus:border-burgundy-500'}`}
              />
              {errors.slug && <p className="mt-1 text-xs text-rose-600">{errors.slug}</p>}
            </Field>
            <Field label="Internal name" htmlFor="page-internal" hint="admin-only label, defaults to the title above" counter={<Counter value={form.internalName.length} max={LIMITS.internalName} />}>
              <input id="page-internal" value={form.internalName} onChange={(e) => updateField('internalName', e.target.value)} className={inputClass} />
              {errors.internalName && <p className="mt-1 text-xs text-rose-600">{errors.internalName}</p>}
            </Field>
            <Field label="Subtitle / intro" htmlFor="page-subtitle" hint="shown under the title on the public page">
              <textarea id="page-subtitle" rows={2} value={form.subtitle} onChange={(e) => updateField('subtitle', e.target.value)} className={inputClass} />
            </Field>
          </Section>

          <Section title="Content" aside={<span className="text-[11px] text-charcoal-600">{blocks.length} block{blocks.length === 1 ? '' : 's'} · {words.toLocaleString()} words</span>}>
            <div className="mb-3"><MarkdownImportExport target="page" blocks={form.content} title={form.title} onApply={(content) => updateField('content', content)} /></div>
            <ArticleBlockEditor blocks={form.content} onChange={(content) => updateField('content', content)} />
          </Section>

          <Section title="Media" description="Hero image — most legal pages don't need one. Rendered inside a controlled container — never cropped or stretched.">
            <MediaPicker label="Hero image" aspect={16 / 9} value={form.heroMedia} onChange={(media) => updateField('heroMedia', media)} />
          </Section>

          <Section title="SEO">
            <Field label="SEO title" htmlFor="page-seo-title" hint="falls back to the page's title">
              <input id="page-seo-title" value={form.seoTitle} onChange={(e) => updateField('seoTitle', e.target.value)} className={inputClass} />
            </Field>
            <Field label="Meta description" htmlFor="page-seo-desc" hint="falls back to the subtitle; about 160 characters show in search results" counter={<Counter value={form.seoDescription.length} max={SEO_DESCRIPTION_GUIDE} soft />}>
              <textarea id="page-seo-desc" rows={2} value={form.seoDescription} onChange={(e) => updateField('seoDescription', e.target.value)} className={inputClass} />
            </Field>
            <Field label="Canonical URL" htmlFor="page-canonical" hint={isSystem ? 'leave blank — the public route is already canonical' : 'only set this if this page is republished from elsewhere'}>
              <input id="page-canonical" value={form.seoCanonical} onChange={(e) => updateField('seoCanonical', e.target.value)} placeholder="https://…" className={inputClass} />
            </Field>
            <MediaPicker label="Social / OG image" aspect={1.91 / 1} value={form.seoOgMedia} onChange={(media) => updateField('seoOgMedia', media)} />
          </Section>

          <Section
            title="Policy dates & review"
            description="Effective date: shown publicly as “Effective date”. Change it yourself when the substance changes; it never moves on its own. Mark as reviewed: records that someone checked the SAVED page; its date is shown publicly as “Last reviewed”, without changing the content or the effective date. On a general page, setting an effective date shows it as a policy document (contents list, dates, no hero image)."
          >
            {page?.key && <PolicyReviewPanel pageKey={page.key} />}
            <Field label="Effective date" htmlFor="page-effective" hint="optional; shown publicly">
              <input id="page-effective" type="date" value={form.effectiveDate} onChange={(e) => updateField('effectiveDate', e.target.value)} className={`${inputClass} sm:w-64`} />
            </Field>
            {!isNew && (
              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-taupe-200 pt-4">
                <div className="text-xs text-charcoal-600">
                  {page?.lastReviewedAt ? (
                    <>
                      Last reviewed {formatDate(page.lastReviewedAt)}
                      {page.lastReviewedBy?.full_name && ` by ${page.lastReviewedBy.full_name}`}
                    </>
                  ) : (
                    'Not yet marked as reviewed.'
                  )}
                  {page?.updatedAt && <p className="mt-1">Last modified (saved) {formatDate(page.updatedAt)}{page.updatedBy?.full_name ? ` by ${page.updatedBy.full_name}` : ''}. Not shown publicly.</p>}
                  {dirty && <p id="review-hint" className="mt-1 font-semibold text-amber-700">Save your changes first: a review records that the saved version was checked.</p>}
                </div>
                <button type="button" onClick={handleMarkReviewed} disabled={reviewing || saving || dirty || !!conflict} aria-describedby={dirty ? 'review-hint' : undefined} className="btn-secondary !px-3 !py-1.5 text-xs disabled:opacity-60">
                  <CheckCircle2 size={13} /> {reviewing ? 'Saving…' : 'Mark as reviewed'}
                </button>
              </div>
            )}
          </Section>

          {!isNew && revisions.length > 0 && (
            <Section title="Revision history" description="Every saved version of this page. View one to compare it with the saved page or load it into the editor.">
              <PageRevisionPanel
                pageId={id}
                page={page}
                revisions={revisions}
                dirty={dirty}
                onLoad={(revision) => {
                  setForm((current) => revisionToForm(revision.data, revision.missingMedia, current))
                  setLoadedRevision(revision.createdAt)
                  toast.info('Earlier version loaded into the editor. Review it, then Save to make it the current version.')
                }}
              />
            </Section>
          )}
        </div>

        <div className="space-y-4">
          <div className="border border-taupe-200 bg-white p-5 lg:sticky lg:top-4">
            <p className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">Publishing</p>
            <div className="mt-2">
              <EditorSaveStatus
                state={saveState}
                lastSavedAt={!isNew ? lastSavedAt : null}
                detail={saveError || (loadedRevision && dirty ? `Editor shows the version from ${formatDate(loadedRevision)}: not saved yet.` : null) || (storageFailed && dirty ? 'This browser could not keep a safety copy: save soon.' : null)}
              />
            </div>
            <p className="mt-2 text-xs text-charcoal-600">
              Status: <strong>{status}</strong>{status === 'published' ? ' (live on the site)' : ' (not visible to visitors)'}
            </p>

            <div className="mt-4 space-y-2">
              {isNew ? (
                <>
                  <button type="button" onClick={() => persist('save')} disabled={saving} className="btn-secondary w-full !py-2 text-xs disabled:opacity-60">
                    <Save size={13} /> {saving ? 'Saving…' : 'Save draft'}
                  </button>
                  <button type="button" onClick={() => persist('publish')} disabled={saving} className="btn-primary w-full !py-2 text-xs disabled:opacity-60">
                    Publish
                  </button>
                </>
              ) : (
                <>
                  <button type="button" onClick={() => persist('save')} disabled={saving || reviewing || !dirty || !!conflict} className="btn-primary w-full !py-2 text-xs disabled:opacity-60">
                    <Save size={13} /> {saving ? 'Saving…' : dirty ? 'Save changes' : 'All changes saved'}
                  </button>
                  {status !== 'published' && (
                    <button type="button" onClick={() => persist('publish')} disabled={saving || reviewing || !!conflict} className="btn-secondary w-full !py-2 text-xs disabled:opacity-60">
                      {dirty ? 'Save and publish' : 'Publish'}
                    </button>
                  )}
                  {status === 'published' && (
                    <button type="button" onClick={switchToDraft} disabled={saving || reviewing || !!conflict} className="w-full py-2 text-xs font-semibold text-charcoal-600 hover:underline disabled:opacity-60">
                      {dirty ? 'Save and switch to draft (take offline)' : 'Switch to draft (take offline)'}
                    </button>
                  )}
                </>
              )}
              {!isNew && !isSystem && (
                <button type="button" onClick={handleDelete} className="w-full py-2 text-xs font-semibold text-rose-600 hover:underline">
                  Delete page
                </button>
              )}
              {!isNew && isSystem && (
                <p className="pt-1 text-center text-[11px] text-charcoal-600/60">Required system pages can't be deleted or archived.</p>
              )}
            </div>
          </div>

          <Link to="/admin/pages" className="block text-center text-xs font-semibold text-charcoal-600 hover:text-burgundy-600">
            &larr; Back to all pages
          </Link>
        </div>
      </div>

      <UnsavedChangesDialog
        open={!!pendingNav}
        saving={saving}
        canSave={!conflict}
        onCancel={() => setPendingNav(null)}
        onDiscard={() => {
          const target = pendingNav
          clearDraft(key)
          setBaseline(form)
          setPendingNav(null)
          navigate(target)
        }}
        onSave={async () => {
          const target = pendingNav
          if (await persist('save')) {
            setPendingNav(null)
            navigate(target)
          }
        }}
      />
    </div>
  )
}
