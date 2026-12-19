import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { blockLimitProblems, describeLimitProblems } from '../../utils/contentLimits'
import { useSelector } from 'react-redux'
import { hasPermission } from '../../utils/permissions'
import { useParams, useNavigate, Link } from 'react-router-dom'
import { toast } from 'react-toastify'
import { Save, Eye, AlertTriangle, X, ChevronDown } from 'lucide-react'
import {
  fetchArticleBySlug,
  fetchArticleRevisions,
  createArticle,
  updateArticle,
  submitArticleForReview,
  requestArticleChanges,
  moveArticleToDraft,
  approveArticle,
  scheduleArticle,
  rescheduleArticle,
  unscheduleArticle,
  publishArticleNow,
  archiveArticle,
} from '../../api/articles'
import { fetchAuthors, fetchTopics, fetchCategories, fetchSeries } from '../../api/taxonomies'
import { fetchAllPeople } from '../../api/people'
import { fetchHistoryAdmin } from '../../api/history'
import { describeValidationDetails } from '../../utils/validationMessages'
import ArticleProvenanceFields from '../../components/cms/ArticleProvenanceFields'
import { editorialUpdatedAtToPayload, expertRowsFromArticle, expertRowsToPayload } from '../../utils/articleProvenance'
import { fetchSponsors } from '../../api/admin'
import { RESERVED_SLUGS } from '../../constants/routes'
import AdminPageHeader from '../../components/cms/AdminPageHeader'
import StatusBadge from '../../components/cms/StatusBadge'
import MediaPicker from '../../components/cms/MediaPicker'
import ArticleBlockEditor from '../../components/cms/ArticleBlockEditor'
import MarkdownImportExport from '../../components/cms/MarkdownImportExport'
import { ARTICLE_BLOCK_TYPES } from '../../constants/contentBlockTypes'
import SourcesEditor from '../../components/cms/SourcesEditor'
import { blankSource, describeSourceErrors, sourcesToPayload, validateSources } from '../../utils/sources'
import ArticleWorkflowPanel from '../../components/cms/ArticleWorkflowPanel'
import ArticleRevisionPanel from '../../components/cms/ArticleRevisionPanel'
import { revisionToArticleForm } from '../../utils/articleRevisions'
import PageLoader from '../../components/ui/PageLoader'
import EmptyState from '../../components/ui/EmptyState'
import EditorSaveStatus from '../../components/cms/EditorSaveStatus'
import UnsavedChangesDialog from '../../components/cms/UnsavedChangesDialog'
import useUnsavedChangesGuard from '../../hooks/useUnsavedChangesGuard'
import { sameContent } from '../../utils/editorState'
import { clearDraft, draftKey, loadDraft, saveDraft } from '../../utils/editorDrafts'
import { describeSaveError } from '../../utils/editorErrors'
import { articleComparable, restoreArticleDraft } from '../../utils/articleEditorState'

function slugify(text) {
  return text
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9\s-]/g, '')
    .replace(/\s+/g, '-')
    .replace(/-+/g, '-')
}

const AI_INVOLVEMENT_OPTIONS = [
  { value: 'none', label: 'None — no AI involvement' },
  { value: 'ai_assisted', label: 'AI-assisted (research, editing help; a human wrote/owns the piece)' },
  { value: 'ai_generated_reviewed', label: 'AI-generated draft, substantially rewritten/reviewed by a human' },
]

function toDatetimeLocalValue(iso) {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

function blankForm(defaultAuthorSlug) {
  return {
    title: '',
    slug: '',
    subtitle: '',
    excerpt: '',
    content: [],
    sources: [],
    heroMedia: null,
    authorSlug: defaultAuthorSlug || '',
    categorySlug: '',
    topicSlugs: [],
    seriesSlug: '',
    tagSlugs: [],
    relatedPersonSlugs: [],
    historySection: false,
    historyPeriodSlugs: [],
    historyCollectionSlugs: [],
    impactAreaSlugs: [],
    experts: [],
    editorialUpdatedAt: '',
    status: 'draft',
    featured: false,
    promoted: false,
    isSponsored: false,
    adsExcluded: false,
    sponsorName: '',
    sponsorDisclosure: '',
    sponsorId: '',
    publishDate: '',
    seoTitle: '',
    seoDescription: '',
    seoCanonical: '',
    seoOgMedia: null,
    commentsMode: 'on',
    commentsCloseAfterDays: 30,
    aiInvolvement: 'none',
    humanReviewed: false,
    aiDisclosureRequired: false,
    aiDisclosureText: '',
    aiEditorialNotes: '',
  }
}

function toForm(article) {
  return {
    title: article.title || '',
    slug: article.slug || '',
    subtitle: article.subtitle || '',
    excerpt: article.excerpt || '',
    content: article.content || [],
    // Every optional field as a string so the inputs stay controlled.
    sources: (article.sources || []).map((s) => ({ ...blankSource(), ...s })),
    heroMedia: article.heroMediaId
      ? { id: article.heroMediaId, mediaPath: article.heroImage, altText: article.heroImageAlt, caption: article.heroImageCaption, credit: article.heroImageCredit }
      : null,
    authorSlug: article.authorSlug || article.author?.slug || '',
    categorySlug: article.categorySlug || '',
    topicSlugs: article.topicSlugs || [],
    seriesSlug: article.seriesSlug || '',
    tagSlugs: article.tagSlugs || [],
    relatedPersonSlugs: article.relatedPersonSlugs || [],
    historySection: Boolean(article.historySection),
    historyPeriodSlugs: article.historyPeriodSlugs || [],
    historyCollectionSlugs: article.historyCollectionSlugs || [],
    impactAreaSlugs: article.impactAreaSlugs || [],
    experts: expertRowsFromArticle(article.expertRefs),
    editorialUpdatedAt: article.editorialUpdatedAt ? String(article.editorialUpdatedAt).slice(0, 10) : '',
    status: article.status || 'draft',
    featured: !!article.featured,
    promoted: !!article.promoted,
    isSponsored: !!article.isSponsored,
    adsExcluded: !!article.adsExcluded,
    sponsorName: article.sponsor?.name || '',
    sponsorDisclosure: article.sponsor?.disclosure || '',
    sponsorId: article.sponsorId ? String(article.sponsorId) : '',
    publishDate: toDatetimeLocalValue(article.publishDate),
    seoTitle: article.seo?.title || '',
    seoDescription: article.seo?.description || '',
    seoCanonical: article.seo?.canonical || '',
    // article.seo.ogImage/ogImageAlt are resolved server-side from
    // seo.ogImageMediaId (see ArticleSchema.get_seo) — reconstructed here
    // the same way heroMedia is above, so MediaPicker has a real
    // mediaPath/altText to render instead of just a bare id.
    seoOgMedia: article.seo?.ogImageMediaId
      ? { id: article.seo.ogImageMediaId, mediaPath: article.seo.ogImage, altText: article.seo.ogImageAlt || '' }
      : null,
    commentsMode: article.commentsMode || 'on',
    commentsCloseAfterDays: article.commentsCloseAfterDays || 30,
    aiInvolvement: article.aiInvolvement || 'none',
    humanReviewed: !!article.humanReviewed,
    aiDisclosureRequired: !!article.aiDisclosureRequired,
    aiDisclosureText: article.aiDisclosureText || '',
    aiEditorialNotes: article.aiEditorialNotes || '',
    scheduledAt: article.scheduledAt || null,
    approvedAt: article.approvedAt || null,
    approvedByName: article.approvedBy?.fullName || null,
  }
}

// Editor sections. The writing flow (Basic info, Hero, Byline, Content,
// Sources) is always open; secondary settings are `collapsible` native
// <details> (keyboard and screen-reader friendly), opening by themselves
// when they already hold something.
function Section({ id, step, title, description, children, collapsible = false, defaultOpen = true }) {
  const heading = (
    <span className="flex items-baseline gap-2">
      {step && <span className="text-[11px] font-semibold tabular-nums text-burgundy-600">{step}</span>}
      <span className="font-serif text-lg font-semibold text-charcoal">{title}</span>
    </span>
  )
  if (collapsible) {
    return (
      <CollapsibleSection id={id} defaultOpen={defaultOpen} heading={heading} description={description}>
        {children}
      </CollapsibleSection>
    )
  }
  return (
    <section id={id} aria-labelledby={`${id}-title`} className="scroll-mt-24 border border-taupe-200 bg-white p-6">
      <h2 id={`${id}-title`}>{heading}</h2>
      {description && <p className="mt-0.5 text-xs text-charcoal-600/80">{description}</p>}
      <div className="mt-4 space-y-4">{children}</div>
    </section>
  )
}

// Opens by itself once it has content (e.g. after the article loads with
// SEO overrides set) until the editor toggles it; never closes on its own.
function CollapsibleSection({ id, defaultOpen, heading, description, children }) {
  const [open, setOpen] = useState(defaultOpen)
  const [touched, setTouched] = useState(false)
  if (defaultOpen && !open && !touched) setOpen(true)
  return (
    <details
      id={id}
      open={open}
      onToggle={(e) => {
        if (e.currentTarget.open !== open) {
          setTouched(true)
          setOpen(e.currentTarget.open)
        }
      }}
      className="group scroll-mt-24 border border-taupe-200 bg-white"
    >
      <summary className="flex cursor-pointer list-none items-center justify-between gap-3 p-6 [&::-webkit-details-marker]:hidden">
        <span className="min-w-0">
          {heading}
          {description && <span className="mt-0.5 block text-xs text-charcoal-600/80">{description}</span>}
        </span>
        <ChevronDown size={16} className="shrink-0 text-charcoal-600 transition-transform group-open:rotate-180" aria-hidden="true" />
      </summary>
      <div className="space-y-4 px-6 pb-6">{children}</div>
    </details>
  )
}

const EDITOR_SECTIONS = [
  ['basic', 'Basic info'],
  ['hero', 'Hero & media'],
  ['byline', 'Byline'],
  ['content', 'Content'],
  ['sources', 'Sources'],
  ['classification', 'Classification'],
  ['relationships', 'Relationships'],
  ['seo', 'SEO & social'],
]

function SectionNav() {
  return (
    <nav aria-label="Editor sections" className="sticky top-0 z-20 -mx-1 flex gap-1 overflow-x-auto border-b border-taupe-200 bg-ivory/95 px-1 py-2 backdrop-blur">
      {EDITOR_SECTIONS.map(([id, label]) => (
        <a key={id} href={`#${id}`} className="shrink-0 px-2.5 py-1 text-xs font-medium text-charcoal-600 hover:bg-white hover:text-burgundy-600">
          {label}
        </a>
      ))}
    </nav>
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
          className="w-full border border-taupe-300 px-3 py-2 text-sm focus:border-burgundy-500 focus:outline-none"
        />
        <button type="button" onClick={commit} className="btn-secondary shrink-0 !px-3 !py-2 text-xs">
          Add
        </button>
      </div>
    </div>
  )
}

export default function AdminArticleEditor() {
  const { id } = useParams()
  const navigate = useNavigate()
  const isNew = !id

  const [authors, setAuthors] = useState([])
  const [topics, setTopics] = useState([])
  const [categories, setCategories] = useState([])
  const [series, setSeries] = useState([])
  const [people, setPeople] = useState([])
  const [historyConfig, setHistoryConfig] = useState(null)

  useEffect(() => {
    let active = true
    fetchHistoryAdmin().then((d) => active && setHistoryConfig(d.config)).catch(() => {})
    return () => { active = false }
  }, [])
  const [sponsors, setSponsors] = useState([])
  const [form, setForm] = useState(undefined)
  const [notFound, setNotFound] = useState(false)
  const [slugTouched, setSlugTouched] = useState(!isNew)
  const [errors, setErrors] = useState({})
  const [saving, setSaving] = useState(false)
  const [loadError, setLoadError] = useState(null)
  // Platform hardening (Batch B): `baseline` is the article as last saved;
  // the editor is dirty while `form` differs from it. `version` is the
  // server's updated_at for conflict detection.
  const userId = useSelector((s) => s.auth.user?.id)
  // AdSense Phase 3: changing "No advertising" is an editor/publisher decision
  // (the server enforces it; this only disables the box for authors).
  const canSetAds = useSelector((s) => hasPermission(s.auth.user, 'articles.manage', 'articles.publish'))
  const [baseline, setBaseline] = useState(undefined)
  const [version, setVersion] = useState(null)
  const [saveError, setSaveError] = useState(null)
  const [conflict, setConflict] = useState(null)
  const [recovery, setRecovery] = useState(null)
  const [recovered, setRecovered] = useState(false)
  const [storageFailed, setStorageFailed] = useState(false)
  const [pendingNav, setPendingNav] = useState(null)
  const busyRef = useRef(false)
  const key = useMemo(() => draftKey(userId, 'article', id), [userId, id])
  const dirty = form !== undefined && baseline !== undefined && !sameContent(articleComparable(form), articleComparable(baseline))
  const [revisions, setRevisions] = useState([])
  const savedSlug = baseline?.slug

  // Batch B4: the revision history, refreshed after every save or workflow
  // change (each one is a new saved version).
  useEffect(() => {
    if (isNew || !savedSlug || !version) return undefined
    let active = true
    fetchArticleRevisions(savedSlug).then((list) => active && setRevisions(list)).catch(() => {})
    return () => {
      active = false
    }
  }, [isNew, savedSlug, version])

  const applySaved = useCallback((saved) => {
    const loaded = toForm(saved)
    setBaseline(loaded)
    setVersion(saved.updatedDate || null)
    return loaded
  }, [])

  useEffect(() => {
    let active = true
    Promise.all([
      // Only active authors are offered for new assignments; an existing
      // article's already-assigned author is preserved below even if they
      // later became archived — a historical byline must never break.
      fetchAuthors({ status: 'active', pageSize: 200 }),
      fetchTopics(),
      fetchCategories(),
      fetchSeries(),
      fetchAllPeople(),
      fetchSponsors(),
      isNew ? Promise.resolve(null) : fetchArticleBySlug(id),
    ])
      .then(([authorRes, topicList, categoryList, seriesList, peopleRes, sponsorList, existing]) => {
        if (!active) return
        let authorList = authorRes.items
        if (existing?.authorSlug && !authorList.some((a) => a.slug === existing.authorSlug)) {
          authorList = [...authorList, { slug: existing.authorSlug, name: `${existing.author?.name || existing.authorSlug} (inactive)`, role: existing.author?.role }]
        }
        setAuthors(authorList)
        setTopics(topicList)
        setCategories(categoryList)
        setSeries(seriesList)
        // A connected profile that isn't in the list (e.g. renamed or
        // deleted since) stays visible so it can be removed.
        const peopleList = [...peopleRes]
        for (const slug of existing?.relatedPersonSlugs || []) {
          if (!peopleList.some((p) => p.slug === slug)) peopleList.push({ slug, name: `${slug} (not found)` })
        }
        setPeople(peopleList)
        setSponsors(sponsorList)
        const initial = isNew ? blankForm(authorList[0]?.slug) : existing ? toForm(existing) : null
        if (initial) {
          setForm(initial)
          setBaseline(initial)
          setVersion(existing?.updatedDate || null)
          const draft = loadDraft(key)
          if (draft && !sameContent(articleComparable(draft.form), articleComparable(initial))) {
            setRecovery({ ...draft, newerOnServer: !!draft.baseVersion && draft.baseVersion !== existing?.updatedDate })
          }
        } else {
          setNotFound(true)
        }
      })
      .catch(() => active && setLoadError('Something went wrong loading the article editor. Please try again.'))
    return () => {
      active = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, isNew])

  // Per-tab safety copy of unsaved work (utils/editorDrafts.js); never
  // written while a recovery offer is still open.
  useEffect(() => {
    if (form === undefined || recovery) return undefined
    if (!dirty) {
      clearDraft(key)
      return undefined
    }
    const t = setTimeout(() => setStorageFailed(!saveDraft(key, form, version)), 400)
    return () => clearTimeout(t)
  }, [form, dirty, key, version, recovery])

  useUnsavedChangesGuard(dirty, (href) => setPendingNav(href))

  function updateField(field, value) {
    setRecovered(false)
    setForm((prev) => {
      const next = { ...prev, [field]: value }
      if (field === 'title' && !slugTouched) {
        next.slug = slugify(value)
      }
      return next
    })
  }

  function validateSlug(slug) {
    if (!slug) return 'Slug is required.'
    if (RESERVED_SLUGS.includes(slug)) return `"${slug}" is a reserved system route and cannot be used as an article slug.`
    return null
  }

  function toggleInList(field, slug) {
    setForm((prev) => ({
      ...prev,
      [field]: prev[field].includes(slug) ? prev[field].filter((s) => s !== slug) : [...prev[field], slug],
    }))
  }

  const needsAiReviewConfirmation = form && form.aiInvolvement !== 'none' && !form.humanReviewed
  const hasNoContent = form && form.content.length === 0

  // Ordinary Save never changes status — a new article is always created
  // as "draft" (every other initial status is rejected server-side; see
  // ArticleListResource.post()'s _CREATABLE_STATUSES), and an existing
  // article's save echoes its current status back unchanged (the backend
  // rejects any other value with a 409 — see ArticleDetailResource.put()).
  // All real status changes go through the ArticleWorkflowPanel actions
  // below instead.
  async function handleSave({ overwrite = false } = {}) {
    if (busyRef.current) return false
    const slugError = validateSlug(form.slug)
    if (slugError) {
      setErrors({ slug: slugError })
      toast.error(slugError)
      return false
    }
    const sourcesError = validateSources(form.sources)
    if (sourcesError) {
      toast.error(sourcesError)
      return false
    }
    const limitMessage = describeLimitProblems(blockLimitProblems(form.content), 'Content')
    if (limitMessage) {
      setSaveError(limitMessage)
      toast.error(limitMessage)
      return false
    }
    setErrors({})
    busyRef.current = true
    setSaving(true)
    setSaveError(null)
    const submitted = form

    const payload = {
      title: form.title,
      slug: form.slug,
      subtitle: form.subtitle || null,
      excerpt: form.excerpt || null,
      heroMediaId: form.heroMedia?.id || null,
      heroImageCaption: form.heroMedia?.caption || null,
      heroImageCredit: form.heroMedia?.credit || null,
      authorSlug: form.authorSlug,
      categorySlug: form.categorySlug || null,
      topicSlugs: form.topicSlugs,
      seriesSlug: form.seriesSlug || null,
      tagSlugs: form.tagSlugs,
      relatedPersonSlugs: form.relatedPersonSlugs,
      // Only sent when the history vocabularies loaded (editors without
      // articles.manage can't manage the section; their saves leave it as is).
      ...(historyConfig ? {
        historySection: form.historySection,
        historyPeriodSlugs: form.historyPeriodSlugs,
        historyCollectionSlugs: form.historyCollectionSlugs,
        impactAreaSlugs: form.impactAreaSlugs,
      } : {}),
      experts: expertRowsToPayload(form.experts),
      editorialUpdatedAt: editorialUpdatedAtToPayload(form.editorialUpdatedAt),
      status: isNew ? 'draft' : form.status,
      featured: form.featured,
      promoted: form.promoted,
      isSponsored: form.isSponsored,
      adsExcluded: !!form.adsExcluded,
      sponsor: form.isSponsored ? { name: form.sponsorName || null, disclosure: form.sponsorDisclosure || null } : null,
      sponsorId: form.isSponsored && form.sponsorId ? Number(form.sponsorId) : null,
      publishDate: form.publishDate ? new Date(form.publishDate).toISOString() : null,
      seo: {
        title: form.seoTitle || null,
        description: form.seoDescription || null,
        canonical: form.seoCanonical || null,
        ogImageMediaId: form.seoOgMedia?.id || null,
      },
      content: form.content,
      sources: sourcesToPayload(form.sources),
      commentsMode: form.commentsMode,
      commentsCloseAfterDays: form.commentsMode === 'close_after' ? Number(form.commentsCloseAfterDays) || null : undefined,
      aiInvolvement: form.aiInvolvement,
      humanReviewed: form.humanReviewed,
      aiDisclosureRequired: form.aiDisclosureRequired,
      aiDisclosureText: form.aiDisclosureText || null,
      aiEditorialNotes: form.aiEditorialNotes || null,
    }

    try {
      const saved = isNew ? await createArticle(payload) : await updateArticle(id, payload, overwrite ? null : version)
      const savedForm = applySaved(saved)
      // Only replace the form if nothing was typed while the save was in
      // flight; newer edits stay on screen (and stay "unsaved").
      setForm((cur) => (sameContent(cur, submitted) ? savedForm : cur))
      setConflict(null)
      setRecovered(false)
      clearDraft(key)
      toast.success(isNew ? 'Article saved as draft.' : 'Article saved.')
      if (isNew || saved.slug !== id) {
        clearDraft(draftKey(userId, 'article', saved.slug))
        navigate(`/admin/articles/${saved.slug}`, { replace: !isNew })
      }
      return true
    } catch (err) {
      const described = describeSaveError(err, 'saving this article')
      const details = err?.response?.data?.error?.details || err?.apiError?.details
      const message = described.conflict
        ? described.message
        : describeSourceErrors(details?.sources) || describeValidationDetails(details) || described.message
      if (described.conflict) setConflict(described.conflict)
      setSaveError(message)
      toast.error(message)
      return false
    } finally {
      busyRef.current = false
      setSaving(false)
    }
  }

  async function loadNewer() {
    try {
      const fresh = await fetchArticleBySlug(id)
      if (!fresh) return
      setForm(applySaved(fresh))
      setConflict(null)
      setSaveError(null)
      clearDraft(key)
      toast.info('The newer saved version is now in the editor. Your unsaved changes were discarded.')
    } catch (err) {
      toast.error(describeSaveError(err, 'loading the article').message)
    }
  }

  // Every workflow action round-trips through the real backend endpoint
  // and, on success, refreshes the whole form from the response — status,
  // scheduledAt/approvedAt, and anything else the transition touched — so
  // the editor never needs a manual page reload to reflect the new state.
  //
  // Platform hardening (Batch B): workflow actions act on the SAVED article,
  // so they are refused while the editor has unsaved changes — otherwise the
  // refreshed form would silently replace the editor's work (the same defect
  // that lost policy content in the page editor).
  function workflowAction(apiCall) {
    return async (...args) => {
      if (dirty) {
        toast.error('Save your changes first: workflow actions apply to the saved article, and your unsaved edits would otherwise be lost.')
        return
      }
      if (busyRef.current) return
      busyRef.current = true
      try {
        const saved = await apiCall(id, ...args)
        setForm(applySaved(saved))
        toast.success(`Article is now "${saved.status.replace(/_/g, ' ')}".`)
      } finally {
        busyRef.current = false
      }
    }
  }

  const handleSubmitReview = workflowAction(submitArticleForReview)
  const handleRequestChanges = workflowAction(requestArticleChanges)
  const handleMoveToDraft = workflowAction(moveArticleToDraft)
  const handleApprove = workflowAction(approveArticle)
  const handleSchedule = workflowAction(scheduleArticle)
  const handleReschedule = workflowAction(rescheduleArticle)
  const handleUnschedule = workflowAction(unscheduleArticle)
  const handleArchive = workflowAction(archiveArticle)

  async function handlePublishNow() {
    if (hasNoContent) {
      toast.error('Article body is required before publishing. Add at least one block in the Content section.')
      return
    }
    if (needsAiReviewConfirmation) {
      toast.error('This article is marked AI-assisted/AI-generated and must be confirmed as human-reviewed before it can be published.')
      return
    }
    await workflowAction(publishArticleNow)()
  }

  if (loadError) return <EmptyState title="Couldn't load the article editor" description={loadError} />
  if (notFound) return <EmptyState title="Article not found" description="This article may have been deleted or the URL is incorrect." />
  if (form === undefined) return <PageLoader />

  return (
    <div>
      {recovery && (
        <div role="alert" className="mb-4 border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900">
          <p className="font-semibold">Unsaved changes from {new Date(recovery.savedAt).toLocaleString()} were found in this browser tab.</p>
          {recovery.newerOnServer && <p className="mt-1">The article has been saved since then; restoring will replace those newer changes when you save.</p>}
          <div className="mt-2 flex flex-wrap gap-3">
            <button type="button" className="font-semibold underline" onClick={() => { setForm((cur) => restoreArticleDraft(recovery.form, cur)); setRecovered(true); setRecovery(null) }}>Restore my unsaved changes</button>
            <button type="button" className="font-semibold underline" onClick={() => { clearDraft(key); setRecovery(null) }}>Discard them</button>
          </div>
        </div>
      )}
      <AdminPageHeader
        title={isNew ? 'New Article' : `Edit: ${form.title || 'Untitled'}`}
        description="Public URL is flat — never /articles/{slug}."
        actions={
          <>
            <StatusBadge status={form.status} />
            {!isNew && form.slug && (
              <a href={`/${form.slug}`} target="_blank" rel="noreferrer" className="btn-secondary !px-4 !py-2 text-xs">
                <Eye size={14} /> Preview
              </a>
            )}
          </>
        }
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="space-y-6">
          <SectionNav />
          <Section id="basic" step="1" title="Basic info">
            <Field label="Title">
              <input value={form.title} onChange={(e) => updateField('title', e.target.value)} className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
            </Field>
            <Field label="Slug" hint={`public URL: womenshapingfutures.org/${form.slug || 'your-slug'}`}>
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
            <Field label="Subtitle / Deck">
              <input value={form.subtitle} onChange={(e) => updateField('subtitle', e.target.value)} className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
            </Field>
            <Field label="Excerpt">
              <textarea rows={2} value={form.excerpt} onChange={(e) => updateField('excerpt', e.target.value)} className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
            </Field>
          </Section>

          <Section id="hero" step="2" title="Hero & media" description="The hero image leads the article and its cards across the site.">
            <MediaPicker label="Hero image" aspect={16 / 9} value={form.heroMedia} onChange={(media) => updateField('heroMedia', media)} />
            {form.heroMedia && (
              <div className="space-y-2">
                <Field label="Hero alt text" hint="edit in Media Library">
                  <input value={form.heroMedia.altText || ''} disabled className="w-full border border-taupe-200 bg-taupe-100/60 px-3 py-2 text-xs text-charcoal-600" />
                </Field>
                <div className="grid grid-cols-2 gap-2">
                  <Field label="Caption">
                    <input
                      value={form.heroMedia.caption || ''}
                      onChange={(e) => updateField('heroMedia', { ...form.heroMedia, caption: e.target.value })}
                      className="w-full border border-taupe-300 px-3 py-2 text-xs focus:border-burgundy-500 focus:outline-none"
                    />
                  </Field>
                  <Field label="Credit">
                    <input
                      value={form.heroMedia.credit || ''}
                      onChange={(e) => updateField('heroMedia', { ...form.heroMedia, credit: e.target.value })}
                      className="w-full border border-taupe-300 px-3 py-2 text-xs focus:border-burgundy-500 focus:outline-none"
                    />
                  </Field>
                </div>
              </div>
            )}
          </Section>

          <Section id="byline" step="3" title="Byline" description="Who wrote it. The author's name links to their public profile.">
            <Field label="Author">
              <select value={form.authorSlug} onChange={(e) => updateField('authorSlug', e.target.value)} className="w-full border border-taupe-300 px-3 py-2 text-sm">
                {authors.map((a) => (
                  <option key={a.slug} value={a.slug}>
                    {a.name}
                    {a.role ? ` — ${a.role}` : ''}
                  </option>
                ))}
              </select>
            </Field>
          </Section>

          <Section
            id="content"
            step="4"
            title="Content"
            description="The article body. Add blocks with the + lines between blocks; use the arrows to reorder."
          >
            <div className="mb-3"><MarkdownImportExport target="article" blocks={form.content} title={form.title} onApply={(content) => updateField('content', content)} /></div>
            <ArticleBlockEditor blocks={form.content} onChange={(content) => updateField('content', content)} blockTypes={ARTICLE_BLOCK_TYPES} />
          </Section>

          <Section
            id="sources"
            step="5"
            title="Sources & references"
            description="Add the reports, studies, official pages, datasets or other sources used to support this article. Sources are shown publicly."
          >
            <SourcesEditor sources={form.sources} onChange={(sources) => updateField('sources', sources)} />
          </Section>

          <Section id="classification" step="6" title="Classification" description="Where the story lives on the site: category, series, topics and tags." collapsible>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <Field label="Category" hint="optional">
                <select value={form.categorySlug} onChange={(e) => updateField('categorySlug', e.target.value)} className="w-full border border-taupe-300 px-3 py-2 text-sm">
                  <option value="">— None —</option>
                  {categories.map((c) => (
                    <option key={c.slug} value={c.slug}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </Field>
              <Field label="Series" hint="optional">
                <select value={form.seriesSlug} onChange={(e) => updateField('seriesSlug', e.target.value)} className="w-full border border-taupe-300 px-3 py-2 text-sm">
                  <option value="">— None —</option>
                  {series.map((s) => (
                    <option key={s.slug} value={s.slug}>
                      {s.name}
                    </option>
                  ))}
                </select>
              </Field>
            </div>
            <Field label="Topics">
              <div className="flex flex-wrap gap-2">
                {topics.map((t) => (
                  <button
                    key={t.slug}
                    type="button"
                    onClick={() => toggleInList('topicSlugs', t.slug)}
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
          </Section>

          <Section
            id="relationships"
            step="7"
            title="Relationships"
            description="People this story mentions or profiles; they link back from their profiles."
            collapsible
            defaultOpen={form.relatedPersonSlugs.length > 0}
          >
            <Field label="People mentioned / profiled" hint="optional">
              <div className="flex max-h-48 flex-wrap gap-2 overflow-y-auto">
                {people.map((p) => (
                  <button
                    key={p.slug}
                    type="button"
                    onClick={() => toggleInList('relatedPersonSlugs', p.slug)}
                    className={`px-2.5 py-1 text-xs font-medium ${form.relatedPersonSlugs.includes(p.slug) ? 'bg-plum-600 text-ivory' : 'bg-taupe-100 text-charcoal-600'}`}
                  >
                    {p.name}
                  </button>
                ))}
              </div>
            </Field>
          </Section>

          {historyConfig && (
            <Section
              id="women-history"
              step="7a"
              title="Women Who Shaped History"
              description="Include this story in the section. Connect the women’s People profiles above; place comes only from their profiles."
              collapsible
              defaultOpen={form.historySection}
            >
              <label className="flex items-center gap-2 text-sm font-semibold text-charcoal">
                <input type="checkbox" checked={form.historySection} onChange={(e) => updateField('historySection', e.target.checked)} />
                Include in Women Who Shaped History
              </label>
              {form.historySection && (
                <div className="mt-4 space-y-4">
                  {[['historyPeriodSlugs', 'periods', 'Historical period(s)', 'optional — leave empty if it can’t be stated reliably'],
                    ['historyCollectionSlugs', 'collections', 'Editorial collections', 'optional'],
                    ['impactAreaSlugs', 'impactAreas', 'Areas of impact', 'optional']].map(([key, vocab, label, hint]) => (
                    <Field key={key} label={label} hint={hint}>
                      <div className="flex flex-wrap gap-2">
                        {(historyConfig[vocab] || []).filter((e) => !e.hidden || form[key].includes(e.id)).map((e) => (
                          <button key={e.id} type="button" onClick={() => toggleInList(key, e.id)}
                            className={`px-2.5 py-1 text-xs font-medium ${form[key].includes(e.id) ? 'bg-plum-600 text-ivory' : 'bg-taupe-100 text-charcoal-600'}`}>
                            {e.label}
                          </button>
                        ))}
                        {(historyConfig[vocab] || []).length === 0 && <span className="text-xs text-charcoal-600">None yet — add them in Studio → Women Who Shaped History.</span>}
                      </div>
                    </Field>
                  ))}
                  <p className="text-xs text-charcoal-600">Record sources and image credits in the Sources section; don’t state facts you can’t source.</p>
                </div>
              )}
            </Section>
          )}

          <Section
            id="provenance"
            step="7b"
            title="Review & provenance"
            description="Who reviewed, fact-checked or contributed expertise. Shown publicly only when recorded here."
            collapsible
            defaultOpen={form.experts.length > 0 || Boolean(form.editorialUpdatedAt)}
          >
            <ArticleProvenanceFields
              rows={form.experts}
              onChange={(experts) => updateField('experts', experts)}
              authors={authors}
              people={people}
              updatedAt={form.editorialUpdatedAt}
              onUpdatedAtChange={(value) => updateField('editorialUpdatedAt', value)}
            />
          </Section>

          <Section
            id="seo"
            step="8"
            title="SEO & social"
            description="Optional overrides; sensible defaults come from the title, excerpt and hero image."
            collapsible
            defaultOpen={Boolean(form.seoTitle || form.seoDescription || form.seoCanonical || form.seoOgMedia)}
          >
            <Field label="SEO title" hint="falls back to the article title">
              <input value={form.seoTitle} onChange={(e) => updateField('seoTitle', e.target.value)} className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
            </Field>
            <Field label="Meta description" hint="falls back to the excerpt">
              <textarea rows={2} value={form.seoDescription} onChange={(e) => updateField('seoDescription', e.target.value)} className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
            </Field>
            <Field label="Canonical URL" hint="only set this if the story is republished from elsewhere">
              <input value={form.seoCanonical} onChange={(e) => updateField('seoCanonical', e.target.value)} placeholder="https://…" className="w-full border border-taupe-300 px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
            </Field>
            <MediaPicker label="Social / OG image" aspect={1.91 / 1} value={form.seoOgMedia} onChange={(media) => updateField('seoOgMedia', media)} />
          </Section>

        </div>

        <div className="space-y-4">
          {!isNew && (
            <ArticleWorkflowPanel
              disabledReason={dirty ? 'Save your changes before changing the workflow status.' : null}
              status={form.status}
              scheduledAt={form.scheduledAt}
              publishedAt={form.publishDate ? new Date(form.publishDate).toISOString() : null}
              approvedAt={form.approvedAt}
              approvedByName={form.approvedByName}
              onSubmitReview={handleSubmitReview}
              onRequestChanges={handleRequestChanges}
              onMoveToDraft={handleMoveToDraft}
              onApprove={handleApprove}
              onSchedule={handleSchedule}
              onReschedule={handleReschedule}
              onUnschedule={handleUnschedule}
              onPublishNow={handlePublishNow}
              onArchive={handleArchive}
              onError={(message) => toast.error(message)}
            />
          )}

          {!isNew && revisions.length > 0 && (
            <div className="border border-taupe-200 bg-white p-5">
              <h2 className="font-serif text-lg font-semibold text-charcoal">Revision history</h2>
              <p className="mt-0.5 text-xs text-charcoal-600/80">Every save is kept. View an earlier version and load its writing into the editor; nothing changes on the site until you save.</p>
              <div className="mt-2">
                <ArticleRevisionPanel
                  slug={savedSlug}
                  savedForm={baseline}
                  toForm={toForm}
                  revisions={revisions}
                  dirty={dirty}
                  onLoad={(revision) => {
                    setForm((current) => revisionToArticleForm(revision.form, revision.missingMedia, current))
                    toast.info('Earlier version loaded into the editor. Review it, then save to make it the current version.')
                  }}
                />
              </div>
            </div>
          )}

          <div className="border border-taupe-200 bg-white p-5">
            <h2 className="font-serif text-lg font-semibold text-charcoal">Publishing</h2>
            <p className="mt-0.5 text-xs text-charcoal-600/80">Placement flags, sponsorship and save.</p>
            <div className="mt-3 space-y-2">
              <label className="flex items-center gap-2 text-sm text-charcoal-600">
                <input type="checkbox" checked={form.featured} onChange={(e) => updateField('featured', e.target.checked)} />
                Featured
              </label>
              <label className="flex items-center gap-2 text-sm text-charcoal-600">
                <input type="checkbox" checked={form.promoted} onChange={(e) => updateField('promoted', e.target.checked)} />
                Promoted
              </label>
              <label className="flex items-center gap-2 text-sm text-charcoal-600">
                <input type="checkbox" checked={form.isSponsored} onChange={(e) => updateField('isSponsored', e.target.checked)} />
                Sponsored content
              </label>
              {form.isSponsored && (
                <div className="space-y-2 pl-6">
                  <select
                    value={form.sponsorId}
                    onChange={(e) => updateField('sponsorId', e.target.value)}
                    className="w-full border border-taupe-300 px-3 py-2 text-xs focus:border-burgundy-500 focus:outline-none"
                  >
                    <option value="">No linked Sponsor record (freeform disclosure below)</option>
                    {sponsors.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.organizationName || `Sponsor #${s.id}`} {s.tier ? `(${s.tier})` : ''}
                      </option>
                    ))}
                  </select>
                  <input
                    value={form.sponsorName}
                    onChange={(e) => updateField('sponsorName', e.target.value)}
                    placeholder="Sponsor name"
                    className="w-full border border-taupe-300 px-3 py-2 text-xs focus:border-burgundy-500 focus:outline-none"
                  />
                  <input
                    value={form.sponsorDisclosure}
                    onChange={(e) => updateField('sponsorDisclosure', e.target.value)}
                    placeholder="Disclosure text"
                    className="w-full border border-taupe-300 px-3 py-2 text-xs focus:border-burgundy-500 focus:outline-none"
                  />
                </div>
              )}
              <label className="flex items-start gap-2 text-sm text-charcoal-600">
                <input
                  type="checkbox"
                  className="mt-0.5"
                  checked={!!form.adsExcluded}
                  disabled={!canSetAds}
                  onChange={(e) => updateField('adsExcluded', e.target.checked)}
                  aria-describedby="article-ads-excluded-help"
                />
                <span>
                  No advertising on this story
                  <span id="article-ads-excluded-help" className="block text-xs text-charcoal-600/80">
                    Advertising never appears on this story, whatever the site-wide setting. Sponsored stories are already excluded.
                    {!canSetAds && ' Only an editor who can publish can change this.'}
                  </span>
                </span>
              </label>
            </div>

            {needsAiReviewConfirmation && (
              <div className="mt-4 flex gap-2 border border-amber-300 bg-amber-50 p-3 text-xs text-amber-800">
                <AlertTriangle size={16} className="shrink-0" />
                <span>This article is marked AI-assisted/AI-generated. It can&apos;t be published until it&apos;s confirmed human-reviewed below.</span>
              </div>
            )}
            {hasNoContent && (
              <div className="mt-2 flex gap-2 border border-amber-300 bg-amber-50 p-3 text-xs text-amber-800">
                <AlertTriangle size={16} className="shrink-0" />
                <span>Add content in the Content section before publishing.</span>
              </div>
            )}

            <div className="mt-4 space-y-2">
              <EditorSaveStatus
                state={saving ? 'saving' : conflict ? 'conflict' : saveError ? 'failed' : recovered && dirty ? 'recovered' : dirty || isNew ? 'dirty' : 'saved'}
                lastSavedAt={!isNew ? version : null}
                detail={saveError || (storageFailed && dirty ? 'This browser could not keep a safety copy: save soon.' : null)}
              />
              {conflict && (
                <div className="border border-rose-300 bg-rose-50 p-3 text-xs text-rose-800">
                  <p>Someone {conflict.updatedBy ? `(${conflict.updatedBy}) ` : ''}saved a newer version of this article after you opened it.</p>
                  <div className="mt-2 flex flex-wrap gap-2">
                    <button type="button" className="font-semibold underline" onClick={loadNewer}>Load the newer version (discard mine)</button>
                    <button type="button" className="font-semibold underline" onClick={() => { if (window.confirm('Replace the newer saved version with what is in this editor?')) handleSave({ overwrite: true }) }}>Keep mine and overwrite</button>
                  </div>
                </div>
              )}
              <button type="button" onClick={() => handleSave()} disabled={saving || !!conflict || (!isNew && !dirty)} className="btn-secondary w-full !py-2 text-xs disabled:opacity-60">
                <Save size={13} /> {saving ? 'Saving…' : !isNew && !dirty ? 'All changes saved' : 'Save'}
              </button>
            </div>
          </div>

          <div className="border border-taupe-200 bg-white p-5">
            <h2 className="font-serif text-lg font-semibold text-charcoal">Comments</h2>
            <p className="mt-1 text-xs text-charcoal-600/70">
              Existing published comments stay visible when comments are off or closed; only new ones stop.
            </p>
            <div className="mt-3 space-y-3">
              <div>
                <label htmlFor="article-comments-mode" className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">New comments</label>
                <select id="article-comments-mode" value={form.commentsMode} onChange={(e) => updateField('commentsMode', e.target.value)}
                  className="mt-1.5 w-full border border-taupe-300 px-3 py-2 text-xs">
                  <option value="on">Comments on</option>
                  <option value="off">Comments off</option>
                  <option value="close_after">Close after a number of days</option>
                </select>
              </div>
              {form.commentsMode === 'close_after' && (
                <div>
                  <label htmlFor="article-comments-days" className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">Days after publication</label>
                  <input id="article-comments-days" type="number" min="1" max="3650" value={form.commentsCloseAfterDays}
                    onChange={(e) => updateField('commentsCloseAfterDays', e.target.value)}
                    className="mt-1.5 w-full border border-taupe-300 px-3 py-2 text-xs" aria-describedby="article-comments-days-hint" />
                  <p id="article-comments-days-hint" className="mt-1 text-xs text-charcoal-600/70">Counted from the publish date; an article without one stays closed.</p>
                </div>
              )}
            </div>
          </div>

          <div className="border border-taupe-200 bg-white p-5">
            <h2 className="font-serif text-lg font-semibold text-charcoal">AI & editorial disclosure</h2>
            <p className="mt-1 text-xs text-charcoal-600/70">
              This is editorial governance, not an AI writer — record how generative AI was used, if at all, and whether a human reviewed it.
            </p>
            <div className="mt-3 space-y-3">
              <Field label="AI involvement">
                <select value={form.aiInvolvement} onChange={(e) => updateField('aiInvolvement', e.target.value)} className="w-full border border-taupe-300 px-3 py-2 text-xs">
                  {AI_INVOLVEMENT_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </Field>
              <label className="flex items-center gap-2 text-sm text-charcoal-600">
                <input type="checkbox" checked={form.humanReviewed} onChange={(e) => updateField('humanReviewed', e.target.checked)} />
                Human-reviewed
              </label>
              <label className="flex items-center gap-2 text-sm text-charcoal-600">
                <input type="checkbox" checked={form.aiDisclosureRequired} onChange={(e) => updateField('aiDisclosureRequired', e.target.checked)} />
                Show a public AI disclosure
              </label>
              {form.aiDisclosureRequired && (
                <Field label="Public disclosure text" hint="shown on the article page — keep it short">
                  <textarea
                    rows={2}
                    value={form.aiDisclosureText}
                    onChange={(e) => updateField('aiDisclosureText', e.target.value)}
                    placeholder="This article was created with assistance from generative AI and reviewed by the Women Shaping Futures editorial team."
                    className="w-full border border-taupe-300 px-3 py-2 text-xs focus:border-burgundy-500 focus:outline-none"
                  />
                </Field>
              )}
              <Field label="Internal editorial notes" hint="CMS-only — never shown publicly">
                <textarea
                  rows={2}
                  value={form.aiEditorialNotes}
                  onChange={(e) => updateField('aiEditorialNotes', e.target.value)}
                  placeholder="e.g. drafted with an LLM from the interview transcript, fact-checked against primary sources"
                  className="w-full border border-taupe-300 px-3 py-2 text-xs focus:border-burgundy-500 focus:outline-none"
                />
              </Field>
            </div>
          </div>

          <Link to="/admin/articles" className="block text-center text-xs font-semibold text-charcoal-600 hover:text-burgundy-600">
            &larr; Back to all articles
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
          if (await handleSave()) {
            setPendingNav(null)
            if (!isNew) navigate(target)
          }
        }}
      />
    </div>
  )
}
