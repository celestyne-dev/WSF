import { useEffect, useMemo, useRef, useState } from 'react'
import { useSelector } from 'react-redux'
import EditorSaveStatus from '../../components/cms/EditorSaveStatus'
import UnsavedChangesDialog from '../../components/cms/UnsavedChangesDialog'
import useUnsavedChangesGuard from '../../hooks/useUnsavedChangesGuard'
import { clearDraft, draftKey, loadDraft, saveDraft } from '../../utils/editorDrafts'
import LimitProblemList from '../../components/cms/LimitProblemList'
import { blockLimitProblems, curriculumLimitProblems, describeLimitProblems, questionProblems, quizSettingProblems } from '../../utils/contentLimits'
import { FINAL_ASSESSMENT_MAX_QUESTIONS } from '../../constants/contentLimits'
import { useParams, useNavigate, Link } from 'react-router-dom'
import { toast } from 'react-toastify'
import { Save, Eye, Archive, Trash2, ChevronUp, ChevronDown, ChevronRight, Plus, Users, ClipboardList, Search, Copy } from 'lucide-react'
import { CURRICULUM_FILTERS, ensureKeys, filterLessons, formatMinutes, initiallyExpanded, lessonIssues, lessonKey, lessonNumber, lessonStats, moduleKey, moduleSummary, moveItem, newUid, programSummary } from '../../utils/curriculumOutline'
import {
  fetchAdminLearningProgram,
  createAdminLearningProgram,
  updateAdminLearningProgram,
  updateAdminLearningCurriculum,
  fetchLearningMaterials,
  uploadLearningMaterial,
  renameLearningMaterial,
  deleteLearningMaterial,
} from '../../api/learning'
import { LearningMaterialsContext } from '../../components/learning/learningMaterialsContext'
import { fetchArticles } from '../../api/articles'
import { fetchResources } from '../../api/resources'
import { fetchEvents } from '../../api/events'
import { fetchProducts } from '../../api/products'
import { fetchAuthors, fetchOrganizations, fetchTopics } from '../../api/taxonomies'
import AdminPageHeader from '../../components/cms/AdminPageHeader'
import StatusBadge from '../../components/cms/StatusBadge'
import MediaPicker from '../../components/cms/MediaPicker'
import { isVideoLesson } from '../../utils/videoEmbed'
import VideoLinkHint from '../../components/cms/VideoLinkHint'
import ArticleBlockEditor from '../../components/cms/ArticleBlockEditor'
import MarkdownImportExport from '../../components/cms/MarkdownImportExport'
import CurriculumJsonTools from '../../components/cms/CurriculumJsonTools'
import { duplicateLesson, duplicateModule, emptyLessons, insertAfter, MAX_NEW_LESSONS } from '../../utils/curriculumDuplicate'
import { duplicateCourse } from '../../api/studioImport'
import QuestionListEditor from '../../components/cms/QuestionListEditor'
import ArticleContent from '../../components/article/ArticleContent'
import { LEARNING_RENDERERS } from '../../components/learning/learningRenderers'
import { LESSON_BLOCK_TYPES } from '../../constants/contentBlockTypes'
import EntitySelect from '../../components/cms/EntitySelect'
import LineListField from '../../components/cms/LineListField'
import { listFieldProblem } from '../../utils/lineList'
import { describeSaveError } from '../../utils/editorErrors'
import { sameContent } from '../../utils/editorState'
import AssessmentSettingsFields from '../../components/cms/AssessmentSettingsFields'
import { DEFAULT_ASSESSMENT_SETTINGS } from '../../utils/assessments'
import ConfirmDialog from '../../components/cms/ConfirmDialog'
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

const PROGRAM_TYPES = [
  { value: 'course', label: 'Course' },
  { value: 'masterclass', label: 'Masterclass' },
  { value: 'program', label: 'Program' },
  { value: 'learning_series', label: 'Learning Series' },
  { value: 'challenge', label: 'Challenge' },
]
const DIFFICULTY_LEVELS = ['beginner', 'intermediate', 'advanced', 'all_levels']
const AUDIENCE_TYPES = ['aspiring_leaders', 'professionals', 'entrepreneurs', 'founders', 'career_changers', 'students', 'general']
const DURATION_UNITS = ['minutes', 'hours', 'days', 'weeks']
const DELIVERY_MODES = [
  { value: 'self_paced', label: 'Self-paced' },
  { value: 'live_online', label: 'Live online' },
  { value: 'in_person', label: 'In person' },
  { value: 'hybrid', label: 'Hybrid' },
]
const ACCESS_TYPES = [
  { value: 'free', label: 'Free — publicly accessible' },
  { value: 'circle_only', label: 'WSF Circle — active Circle membership required' },
  { value: 'external', label: 'External — enrollment hosted elsewhere' },
  { value: 'product', label: 'Product — commercial access via Shop' },
]
// Descriptive only (backend SELECTABLE_PRIMARY_FORMATS); '' = automatic.
// Server limits (backend/app/schemas/learning.py LearningProgramInputSchema),
// shown and checked before saving.
const LIMITS = { learningOutcomes: 12, outcomeLength: 300, skills: 12, skillLength: 60, title: 200, subtitle: 300 }

const PRIMARY_FORMATS = [
  { value: 'mixed', label: 'Mixed media (recommended)' },
  { value: 'text', label: 'Text-based' },
  { value: 'video', label: 'Video-based' },
  { value: 'external', label: 'External course' },
  { value: '', label: 'Automatic — worked out from the lessons' },
]

// Text-first: reading/doing lessons first; video stays available but last.
const LESSON_TYPES = [
  { value: 'text', label: 'Text lesson (recommended)' },
  { value: 'activity', label: 'Activity / exercise' },
  { value: 'article', label: 'Existing Article' },
  { value: 'resource', label: 'Existing Resource' },
  { value: 'external_link', label: 'External link' },
  { value: 'video', label: 'Video (optional)' },
  { value: 'recording', label: 'Recording of a live session (optional)' },
]

async function searchAuthors(query) {
  const res = await fetchAuthors({ query, pageSize: 8 })
  return res.items.map((a) => ({ value: a.slug, label: a.name, sublabel: a.role || undefined }))
}
async function searchOrganizations(query) {
  const res = await fetchOrganizations({ query, pageSize: 8 })
  return res.items.map((o) => ({ value: o.slug, label: o.name }))
}
async function searchProducts(query) {
  const res = await fetchProducts({ query, pageSize: 8 })
  return res.items.map((p) => ({ value: p.slug, label: p.name }))
}
async function searchEvents(query) {
  const res = await fetchEvents({ query, pageSize: 8 })
  return res.items.map((e) => ({ value: e.slug, label: e.title, sublabel: e.date || undefined }))
}
async function searchArticles(query) {
  const res = await fetchArticles({ query, pageSize: 8 })
  return res.items.map((a) => ({ value: a.slug, label: a.title }))
}
async function searchResources(query) {
  const res = await fetchResources({ q: query, pageSize: 8 })
  return res.items.map((r) => ({ value: r.slug, label: r.name }))
}
async function searchTopics(query) {
  const all = await fetchTopics()
  const q = (query || '').toLowerCase()
  return all.filter((t) => !q || t.name.toLowerCase().includes(q)).slice(0, 12).map((t) => ({ value: t.slug, label: t.name }))
}

// Mirrors backend app/services/learning_access.is_lifetime_eligible_program
// (the server decides; this only explains the setting in Studio).
function lifetimeAccessExplanation(form) {
  if (form.providerOrganizationSlug) return 'Partner-provided courses are never included in WSF Lifetime, whatever this setting says.'
  if (form.accessType === 'external') return 'External-enrollment courses are never included in WSF Lifetime.'
  if (form.accessType === 'free') return 'Free courses cost nothing for everyone, so this setting has no effect.'
  if (form.accessType === 'circle_only') return 'Every WSF Circle tier, Lifetime included, opens WSF Circle courses — this setting has no effect.'
  if (form.lifetimeAccess === 'excluded') return 'Lifetime members will need to buy this course.'
  return 'Included for Lifetime members when the linked Product is a digital or downloadable product (services and physical products never are).'
}

function blankForm() {
  return {
    title: '',
    slug: '',
    subtitle: '',
    shortDescription: '',
    programType: 'course',
    difficultyLevel: '',
    audience: [],
    topicSlugs: [],
    overview: [],
    learningOutcomes: [],
    skills: [],
    prerequisites: [],
    lifetimeAccess: 'default',
    finalAssessmentQuestions: [],
    finalAssessmentRequired: false,
    finalAssessmentPassingScore: 70,
    finalAssessmentSettings: null,
    completionRules: null,
    savedCompletionRules: null,
    sequentialUnlock: 'off',
    durationValue: '',
    durationUnit: '',
    heroMedia: null,
    primaryInstructorSlug: null,
    coInstructorSlugs: [],
    providerOrganizationSlug: null,
    deliveryMode: 'self_paced',
    eventSlugs: [],
    // Descriptive format (Learning expansion Phase 2): new courses default
    // to Mixed media; '' = Automatic (worked out from the lessons).
    primaryFormat: 'mixed',
    accessType: 'free',
    // New free courses ask learners to register and enroll (Phase 2).
    registrationRequired: true,
    productSlug: null,
    checkoutMode: 'account',
    externalUrl: '',
    certificateEnabled: false,
    certificateTitle: '',
    certificateSignatoryName: '',
    certificateSignatoryTitle: '',
    relatedArticleSlugs: [],
    relatedResourceSlugs: [],
    featured: false,
    status: 'draft',
    seoTitle: '',
    seoDescription: '',
    seoCanonical: '',
    seoOgMedia: null,
  }
}

function toForm(p) {
  return {
    title: p.title || '',
    slug: p.slug || '',
    subtitle: p.subtitle || '',
    shortDescription: p.shortDescription || '',
    programType: p.programType || 'course',
    difficultyLevel: p.difficultyLevel || '',
    audience: p.audience || [],
    topicSlugs: (p.topics || []).map((t) => t.slug),
    overview: p.overview || [],
    learningOutcomes: p.learningOutcomes || [],
    skills: p.skills || [],
    prerequisites: p.prerequisites || [],
    lifetimeAccess: p.lifetimeAccess || 'default',
    finalAssessmentQuestions: p.finalAssessmentQuestions || [],
    finalAssessmentRequired: !!p.finalAssessmentRequired,
    finalAssessmentPassingScore: p.finalAssessmentPassingScore || 70,
    finalAssessmentSettings: p.finalAssessmentSettings || null,
    completionRules: p.completionRules || null,
    savedCompletionRules: p.completionRules || null,
    sequentialUnlock: p.sequentialUnlock || 'off',
    durationValue: p.durationValue ?? '',
    durationUnit: p.durationUnit || '',
    heroMedia: p.heroMedia || null,
    primaryInstructorSlug: p.primaryInstructor?.slug || null,
    coInstructorSlugs: (p.coInstructors || []).map((i) => i.slug),
    providerOrganizationSlug: p.providerOrganization?.slug || null,
    deliveryMode: p.deliveryMode || 'self_paced',
    eventSlugs: (p.events || []).map((e) => e.slug),
    accessType: p.accessType || 'free',
    registrationRequired: !!p.registrationRequired,
    primaryFormat: p.primaryFormat || '',
    productSlug: p.product?.slug || null,
    checkoutMode: p.checkoutMode || 'account',
    externalUrl: p.externalUrl || '',
    certificateEnabled: !!p.certificateEnabled,
    certificateTitle: p.certificateTitle || '',
    certificateSignatoryName: p.certificateSignatoryName || '',
    certificateSignatoryTitle: p.certificateSignatoryTitle || '',
    relatedArticleSlugs: (p.relatedArticles || []).map((a) => a.slug),
    relatedResourceSlugs: (p.relatedResources || []).map((r) => r.slug),
    featured: !!p.featured,
    status: p.status || 'draft',
    seoTitle: p.seo?.title || '',
    seoDescription: p.seo?.description || '',
    seoCanonical: p.seo?.canonical || '',
    seoOgMedia: p.seo?.ogImageMediaId ? { id: p.seo.ogImageMediaId } : null,
  }
}

function modulesToForm(p) {
  return (p.modules || []).map((m) => ({
    id: m.id,
    title: m.title,
    description: m.description || '',
    assessment: m.assessment || null,
    lessons: (m.lessons || []).map((l) => ({
      id: l.id,
      title: l.title,
      lessonType: l.lessonType || 'text',
      summary: l.summary || '',
      content: l.content || [],
      articleSlug: l.article?.slug || null,
      resourceSlug: l.resource?.slug || null,
      externalUrl: l.externalUrl || '',
      durationMinutes: l.durationMinutes ?? '',
      isPreview: !!l.isPreview,
      transcript: l.transcript || '',
      captionsUrl: l.captionsUrl || '',
      thumbnail: l.thumbnail || null,
    })),
  }))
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

const inputClass = 'w-full border border-taupe-300 px-3 py-2 text-sm focus:border-burgundy-500 focus:outline-none'

// Text-first lesson authoring with the grouped learning-block picker, plus
// an in-Studio preview (rendered here, so draft lessons are never exposed
// publicly). Knowledge checks are not gradable in the preview.
function LessonContentEditor({ lesson, onChange, title = 'Lesson content', hint = null }) {
  const [preview, setPreview] = useState(false)
  return (
    <div className="border border-taupe-200">
      <div className="flex items-center justify-between border-b border-taupe-200 bg-taupe-50 px-3 py-1.5" role="tablist" aria-label={`${title} view`}>
        <p className="text-[11px] font-semibold uppercase tracking-wide text-charcoal-600">{title}</p>
        <div className="flex gap-1">
          <button type="button" role="tab" aria-selected={!preview} onClick={() => setPreview(false)} className={`px-2.5 py-1 text-xs font-semibold ${!preview ? 'bg-plum-600 text-ivory' : 'text-charcoal-600'}`}>Edit</button>
          <button type="button" role="tab" aria-selected={preview} onClick={() => setPreview(true)} className={`px-2.5 py-1 text-xs font-semibold ${preview ? 'bg-plum-600 text-ivory' : 'text-charcoal-600'}`}>Preview</button>
        </div>
      </div>
      {hint && <p className="border-b border-taupe-200 px-3 py-1.5 text-[11px] text-charcoal-600">{hint}</p>}
      <div className="p-2">
        {preview ? (
          <div className="mx-auto max-w-[720px] bg-ivory px-4 py-6">
            <h3 className="font-serif text-2xl font-semibold text-charcoal">{lesson.title || 'Untitled lesson'}</h3>
            {lesson.summary && <p className="mt-2 text-lg text-charcoal-600">{lesson.summary}</p>}
            {lesson.content?.length ? (
              <ArticleContent variant="article" blocks={lesson.content} extraRenderers={LEARNING_RENDERERS} rendererProps={{ lessonId: null }} />
            ) : (
              <p className="mt-4 text-sm text-charcoal-600">Nothing to preview yet.</p>
            )}
          </div>
        ) : (
          <>
            <div className="mb-2"><MarkdownImportExport target="lesson" blocks={lesson.content} title={lesson.title} onApply={onChange} /></div>
            <ArticleBlockEditor blocks={lesson.content} onChange={onChange} blockTypes={LESSON_BLOCK_TYPES} />
          </>
        )}
      </div>
    </div>
  )
}

function LessonIndicators({ lesson }) {
  const s = lessonStats(lesson)
  const issues = lessonIssues(lesson)
  const chips = []
  if (issues.length) chips.push(['issue', issues.join(' · '), 'bg-amber-100 text-amber-900'])
  if (s.quizzes) chips.push(['quiz', 'Quiz', 'bg-plum-50 text-plum-700'])
  if (s.knowledgeChecks) chips.push(['kc', `${s.knowledgeChecks} check${s.knowledgeChecks === 1 ? '' : 's'}`, 'bg-plum-50 text-plum-700'])
  if (s.assignments) chips.push(['asg', 'Assignment', 'bg-plum-50 text-plum-700'])
  if (s.materials) chips.push(['mat', `${s.materials} file${s.materials === 1 ? '' : 's'}`, 'bg-taupe-100 text-charcoal'])
  if (s.audio) chips.push(['aud', `${s.audio} audio`, 'bg-taupe-100 text-charcoal'])
  if (s.videos) chips.push(['vid', `${s.videos} video${s.videos === 1 ? '' : 's'}`, 'bg-taupe-100 text-charcoal'])
  if (lesson.isPreview) chips.push(['prev', 'Free preview', 'bg-emerald-50 text-emerald-800'])
  if (!chips.length) return null
  return (
    <span className="flex flex-wrap gap-1">
      {chips.map(([k, label, cls]) => <span key={k} data-lesson-indicator={k} className={`px-1.5 py-0.5 text-[10px] font-semibold ${cls}`}>{label}</span>)}
    </span>
  )
}

// Hardening C5: one lesson in the outline. Collapsed it is a single row
// (number, title, type, duration, indicators) and mounts no editors; its
// unsaved content lives in the course editor's state, so collapsing and
// expanding never loses anything.
function LessonEditor({ lesson, number, expanded, onToggle, onChange, onRemove, onDuplicate, onMoveUp, onMoveDown, canMoveUp, canMoveDown, reorderNote }) {
  function patch(fields) {
    onChange({ ...lesson, ...fields })
  }
  const bodyId = `lesson-body-${(lessonKey(lesson) || number).replace(/[^\w-]/g, '')}`
  const title = lesson.title || 'Untitled lesson'
  const typeLabel = LESSON_TYPES.find((t) => t.value === lesson.lessonType)?.label || lesson.lessonType
  const mins = Number(lesson.durationMinutes) > 0 ? `${Number(lesson.durationMinutes)} min` : null
  return (
    <div className="border border-taupe-200 bg-white" data-lesson-row={number}>
      <div className="flex flex-wrap items-center gap-2 px-3 py-2">
        <button type="button" onClick={onToggle} aria-expanded={expanded} aria-controls={bodyId} className="flex min-w-0 flex-1 items-center gap-2 text-left">
          {expanded ? <ChevronDown size={15} aria-hidden="true" /> : <ChevronRight size={15} aria-hidden="true" />}
          <span className="font-mono text-xs text-charcoal-600">{number}</span>
          <span className="truncate text-sm font-semibold text-charcoal">{title}</span>
          <span className="shrink-0 text-[11px] text-charcoal-600">{typeLabel}{mins ? ` · ${mins}` : ''}</span>
        </button>
        <LessonIndicators lesson={lesson} />
        <div className="flex items-center gap-1">
          <button type="button" onClick={onMoveUp} disabled={!canMoveUp} aria-label={`Move lesson ${number} “${title}” up`} title={reorderNote || undefined} className="p-1 text-charcoal-600 hover:text-charcoal disabled:opacity-30">
            <ChevronUp size={15} />
          </button>
          <button type="button" onClick={onMoveDown} disabled={!canMoveDown} aria-label={`Move lesson ${number} “${title}” down`} title={reorderNote || undefined} className="p-1 text-charcoal-600 hover:text-charcoal disabled:opacity-30">
            <ChevronDown size={15} />
          </button>
          <button type="button" onClick={onDuplicate} aria-label={`Duplicate lesson ${number} “${title}”`} title="Duplicate (unsaved copy, no learner records)" className="p-1 text-charcoal-600 hover:text-charcoal">
            <Copy size={15} />
          </button>
          <button type="button" onClick={onRemove} aria-label={`Remove lesson ${number} “${title}”`} className="p-1 text-charcoal-600 hover:text-rose-600">
            <Trash2 size={15} />
          </button>
        </div>
      </div>
      {expanded && (
        <div id={bodyId} className="border-t border-taupe-200 p-3">
      <div className="space-y-2">
        <input value={lesson.title} onChange={(e) => patch({ title: e.target.value })} placeholder="Lesson title" className={inputClass} />
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          <select value={lesson.lessonType} onChange={(e) => patch({ lessonType: e.target.value })} className={inputClass}>
            {LESSON_TYPES.map((t) => (
              <option key={t.value} value={t.value}>{t.label}</option>
            ))}
          </select>
          <input
            type="number"
            min="0"
            value={lesson.durationMinutes}
            onChange={(e) => patch({ durationMinutes: e.target.value })}
            placeholder="Duration (minutes, optional)"
            className={inputClass}
          />
        </div>
        <input value={lesson.summary} onChange={(e) => patch({ summary: e.target.value })} placeholder="Short summary (optional)" className={inputClass} />
        <label className="flex items-start gap-2 text-xs text-charcoal">
          <input type="checkbox" className="mt-0.5" checked={!!lesson.isPreview} onChange={(e) => patch({ isPreview: e.target.checked })} />
          <span>
            <span className="font-semibold">Free preview</span> — anyone can read this lesson without enrolling, signing in or paying.
            Knowledge-check answers stay hidden; the final assessment and other lessons stay locked.
          </span>
        </label>

        {lesson.lessonType === 'article' && (
          <EntitySelect value={lesson.articleSlug} onChange={(v) => patch({ articleSlug: v })} loadOptions={searchArticles} placeholder="Search articles to link…" />
        )}
        {lesson.lessonType === 'resource' && (
          <EntitySelect value={lesson.resourceSlug} onChange={(v) => patch({ resourceSlug: v })} loadOptions={searchResources} placeholder="Search resources to link…" />
        )}
        {lesson.lessonType === 'external_link' && (
          <input value={lesson.externalUrl} onChange={(e) => patch({ externalUrl: e.target.value })} placeholder="https://…" className={inputClass} />
        )}
        {isVideoLesson(lesson) && (
          <div className="space-y-2 border border-taupe-200 p-3">
            <p className="text-[11px] text-charcoal-600/70">
              {lesson.lessonType === 'recording'
                ? 'A recording of a webinar, masterclass, event or live session.'
                : 'A video made for this course.'}{' '}
              WSF does not host video: paste the public watch link. The provider is detected automatically.
            </p>
            <input value={lesson.externalUrl} onChange={(e) => patch({ externalUrl: e.target.value })} placeholder="Video link, e.g. https://www.youtube.com/watch?v=…" aria-label="Video link" className={inputClass} />
            <VideoLinkHint url={lesson.externalUrl} />
            <input value={lesson.captionsUrl || ''} onChange={(e) => patch({ captionsUrl: e.target.value })} placeholder="Captions file link (optional, https://…)" aria-label="Captions file link" className={inputClass} />
            <textarea value={lesson.transcript || ''} onChange={(e) => patch({ transcript: e.target.value })} rows={3} placeholder="Transcript (optional)" aria-label="Transcript" className={inputClass} />
            <EntitySelect value={lesson.resourceSlug} onChange={(v) => patch({ resourceSlug: v })} loadOptions={searchResources} placeholder="Supporting slides or handout Resource (optional)…" />
            <MediaPicker label="Thumbnail (optional, shown when the video opens as a link)" aspect={16 / 9} value={lesson.thumbnail || null} onChange={(media) => patch({ thumbnail: media })} />
          </div>
        )}
        {/* Every lesson type can carry ordered blocks (Learning expansion
            Phase 2): written notes under a video, a summary and knowledge
            check after a linked article, and so on. Only `content` changes
            here, so the lesson's other fields are untouched. */}
        <LessonContentEditor
          lesson={lesson}
          onChange={(content) => patch({ content })}
          title={lesson.lessonType === 'text' || lesson.lessonType === 'activity' ? 'Lesson content' : 'Notes and supporting content'}
          hint={lesson.lessonType === 'text' || lesson.lessonType === 'activity' ? null : 'Optional. Shown with this lesson’s main content: add notes, more videos, a summary, knowledge checks or materials.'}
        />
      </div>
        </div>
      )}
    </div>
  )
}

function ModuleEditor({ module, index, expanded, onToggle, expandedLessons, onToggleLesson, onLessonAdded, visibleLessons, reorderLocked, announce, onChange, onRemove, onDuplicate, onMoveUp, onMoveDown, canMoveUp, canMoveDown }) {
  const [addCount, setAddCount] = useState(3)
  function patch(fields) {
    onChange({ ...module, ...fields })
  }
  function addLesson() {
    const uid = newUid('l')
    patch({ lessons: [...module.lessons, { _uid: uid, title: '', lessonType: 'text', summary: '', content: [], articleSlug: null, resourceSlug: null, externalUrl: '', durationMinutes: '', isPreview: false }] })
    onLessonAdded(uid)
  }
  // Hardening C7: several empty draft lessons at once (titled so the
  // curriculum can be saved straight away), and lesson duplication.
  function addLessons() {
    const made = emptyLessons(addCount, module.lessons.length)
    patch({ lessons: [...module.lessons, ...made] })
    announce(`${made.length} empty lesson${made.length === 1 ? '' : 's'} added to module ${index + 1}. Save the curriculum to keep them.`)
  }
  function duplicateLessonAt(i) {
    const copy = duplicateLesson(module.lessons[i])
    patch({ lessons: insertAfter(module.lessons, i, copy) })
    onLessonAdded(copy._uid)
    announce(`Copy of “${module.lessons[i].title || 'Untitled'}” added after it. Save the curriculum to keep it.`)
  }
  function updateLessonAt(i, next) {
    patch({ lessons: module.lessons.map((l, idx) => (idx === i ? next : l)) })
  }
  function removeLessonAt(i) {
    patch({ lessons: module.lessons.filter((_, idx) => idx !== i) })
  }
  function moveLessonAt(i, dir) {
    const moved = moveItem(module.lessons, i, dir)
    if (!moved) return
    patch({ lessons: moved.list })
    announce(`Lesson “${module.lessons[i].title || 'Untitled'}” moved to position ${moved.position} of ${moved.of} in module ${index + 1}.`)
  }
  const summary = moduleSummary(module)
  const title = module.title || 'Untitled module'
  const bodyId = `module-body-${(moduleKey(module) || `p${index}`).replace(/[^\w-]/g, '')}`
  const duration = formatMinutes(summary.minutes)
  const shown = visibleLessons ? module.lessons.filter((l, i) => visibleLessons.has(lessonKey(l) || `p${index}-${i}`)) : module.lessons
  if (visibleLessons && shown.length === 0) return null

  return (
    <div className="border border-taupe-300 bg-blush-50/40" data-module-row={index + 1}>
      <div className="flex flex-wrap items-center gap-2 p-3">
        <button type="button" onClick={onToggle} aria-expanded={expanded} aria-controls={bodyId} className="flex min-w-0 flex-1 items-center gap-2 text-left">
          {expanded ? <ChevronDown size={16} aria-hidden="true" /> : <ChevronRight size={16} aria-hidden="true" />}
          <span className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">Module {index + 1}</span>
          <span className="truncate text-sm font-semibold text-charcoal">{title}</span>
        </button>
        <span className="text-[11px] text-charcoal-600" data-module-summary>
          {summary.lessons} lesson{summary.lessons === 1 ? '' : 's'}
          {duration ? ` · ${duration}` : ''}
          {summary.missingDuration && summary.lessons ? ` · ${summary.missingDuration} without a duration` : ''}
          {summary.assessment ? ` · assessment (${summary.assessment.questions} question${summary.assessment.questions === 1 ? '' : 's'})` : ''}
        </span>
        {(summary.lessonsWithIssues > 0 || summary.untitled) && (
          <span className="bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold text-amber-900">
            {summary.untitled ? 'No module title' : ''}{summary.untitled && summary.lessonsWithIssues ? ' · ' : ''}{summary.lessonsWithIssues ? `${summary.lessonsWithIssues} lesson${summary.lessonsWithIssues === 1 ? '' : 's'} need attention` : ''}
          </span>
        )}
        <div className="flex items-center gap-1">
          <button type="button" onClick={onMoveUp} disabled={!canMoveUp || reorderLocked} aria-label={`Move module ${index + 1} “${title}” up`} className="p-1 text-charcoal-600 hover:text-charcoal disabled:opacity-30">
            <ChevronUp size={15} />
          </button>
          <button type="button" onClick={onMoveDown} disabled={!canMoveDown || reorderLocked} aria-label={`Move module ${index + 1} “${title}” down`} className="p-1 text-charcoal-600 hover:text-charcoal disabled:opacity-30">
            <ChevronDown size={15} />
          </button>
          <button type="button" onClick={onDuplicate} aria-label={`Duplicate module ${index + 1} “${title}”`} title="Duplicate with its lessons (unsaved copy, no learner records)" className="p-1 text-charcoal-600 hover:text-charcoal">
            <Copy size={15} />
          </button>
          <button type="button" onClick={onRemove} aria-label={`Remove module ${index + 1} “${title}”`} className="p-1 text-charcoal-600 hover:text-rose-600">
            <Trash2 size={15} />
          </button>
        </div>
      </div>
      {(expanded || visibleLessons) && (
        <div id={bodyId} className="border-t border-taupe-300 p-4">
          {expanded && (
            <div className="space-y-2">
              <input value={module.title} onChange={(e) => patch({ title: e.target.value })} placeholder="Module title" aria-label={`Module ${index + 1} title`} className={inputClass} />
              <textarea rows={2} value={module.description} onChange={(e) => patch({ description: e.target.value })} placeholder="Module description (optional)" aria-label={`Module ${index + 1} description`} className={inputClass} />
            </div>
          )}
          <div className="mt-3 space-y-2">
            {module.lessons.map((lesson, i) => {
              const key = lessonKey(lesson) || `p${index}-${i}`
              if (visibleLessons && !visibleLessons.has(key)) return null
              return (
                <LessonEditor
                  key={key}
                  lesson={lesson}
                  number={lessonNumber(index, i)}
                  expanded={expandedLessons.has(key)}
                  onToggle={() => onToggleLesson(key)}
                  onChange={(next) => updateLessonAt(i, next)}
                  onRemove={() => removeLessonAt(i)}
                  onDuplicate={() => duplicateLessonAt(i)}
                  onMoveUp={() => moveLessonAt(i, -1)}
                  onMoveDown={() => moveLessonAt(i, 1)}
                  canMoveUp={i > 0 && !reorderLocked}
                  canMoveDown={i < module.lessons.length - 1 && !reorderLocked}
                  reorderNote={reorderLocked ? 'Clear the search or filter to reorder' : null}
                />
              )
            })}
          </div>
          {expanded && !visibleLessons && (
            <>
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <button type="button" onClick={addLesson} className="btn-secondary !px-3 !py-1.5 text-xs">
                  <Plus size={13} /> Add lesson
                </button>
                <span className="inline-flex items-center gap-1 text-xs">
                  <label htmlFor={`${bodyId}-add-count`} className="sr-only">Number of empty lessons to add</label>
                  <input id={`${bodyId}-add-count`} type="number" min="1" max={MAX_NEW_LESSONS} value={addCount}
                    onChange={(e) => setAddCount(e.target.value)} className="w-14 border border-taupe-300 px-2 py-1 text-xs" />
                  <button type="button" onClick={addLessons} className="font-semibold text-burgundy-600 hover:underline" data-add-several>
                    Add {Math.max(1, Math.min(MAX_NEW_LESSONS, Math.floor(Number(addCount) || 0)))} empty lessons
                  </button>
                </span>
              </div>
              <ModuleAssessmentEditor value={module.assessment} onChange={(assessment) => patch({ assessment })} />
            </>
          )}
        </div>
      )}
    </div>
  )
}

// Phase 6: an optional graded assessment shown after the module's last lesson.
function ModuleAssessmentEditor({ value, onChange }) {
  const [confirmRemove, setConfirmRemove] = useState(false)
  if (!value) {
    return (
      <button type="button" onClick={() => onChange({ ...DEFAULT_ASSESSMENT_SETTINGS, questions: [] })} className="mt-3 ml-2 inline-flex items-center gap-1 text-xs font-semibold text-burgundy-600">
        <Plus size={13} /> Add module assessment
      </button>
    )
  }
  return (
    <div className="mt-4 border border-taupe-200 bg-white p-3">
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">Module assessment</span>
        <button type="button" onClick={() => setConfirmRemove(true)} className="text-xs font-semibold text-burgundy-600">Remove</button>
      </div>
      <div className="mt-2 space-y-3">
        <AssessmentSettingsFields value={value} onChange={(settings) => onChange({ ...value, ...settings })} idPrefix="module-assessment" />
        <QuestionListEditor questions={value.questions || []} onChange={(questions) => onChange({ ...value, questions })} max={25} graded />
      </div>
      {confirmRemove && (
        <ConfirmDialog
          title="Remove this module assessment?"
          description="Learners' past attempts and scores are kept, but the assessment disappears from the module when you save the curriculum."
          confirmLabel="Remove assessment"
          onConfirm={() => { setConfirmRemove(false); onChange(null) }}
          onCancel={() => setConfirmRemove(false)}
        />
      )}
    </div>
  )
}

// Platform hardening Batch B4: the curriculum is controlled by the course
// editor (so one unsaved-changes guard and one safety copy cover the course
// details AND the curriculum), saved with the version it was loaded at, and
// locked while a save is in flight so lessons created by that save can never
// be sent a second time without their new ids.
function CurriculumEditor({ programId, programTitle, modules, setModules, dirty, version, onSaved, saveRef }) {
  const [saving, setSaving] = useState(false)
  const [limitProblems, setLimitProblems] = useState([])
  const [conflict, setConflict] = useState(null)
  const [saveError, setSaveError] = useState(null)

  // Hardening C5: outline state (UI only; never saved). Lessons start
  // collapsed in a large course so only the ones being edited mount editors.
  const [expandedLessons, setExpandedLessons] = useState(() => initiallyExpanded(modules))
  const [collapsedModules, setCollapsedModules] = useState(() => new Set())
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState('all')
  const [announcement, setAnnouncement] = useState('')
  const visibleLessons = useMemo(() => filterLessons(modules, { query, filter }), [modules, query, filter])
  const totals = programSummary(modules)
  const allLessonKeys = () => modules.flatMap((m, mi) => (m.lessons || []).map((l, li) => lessonKey(l) || `p${mi}-${li}`))
  const toggleIn = (setter) => (key) => setter((cur) => {
    const next = new Set(cur)
    if (next.has(key)) next.delete(key)
    else next.add(key)
    return next
  })
  const toggleLesson = toggleIn(setExpandedLessons)
  const toggleModule = toggleIn(setCollapsedModules)
  function expandAll() {
    setCollapsedModules(new Set())
    setExpandedLessons(new Set(allLessonKeys()))
  }
  function collapseAll() {
    setExpandedLessons(new Set())
  }

  function addModule() {
    const uid = newUid('m')
    setModules((cur) => [...cur, { _uid: uid, title: '', description: '', lessons: [] }])
  }
  function updateAt(i, next) {
    setModules((cur) => cur.map((m, idx) => (idx === i ? next : m)))
  }
  function removeAt(i) {
    setModules((cur) => cur.filter((_, idx) => idx !== i))
  }
  // Hardening C7: an unsaved copy of a module with its lessons and
  // assessment; new rows (and new quiz/assignment ids) are created on save.
  function duplicateModuleAt(i) {
    const copy = duplicateModule(modules[i])
    setModules((cur) => insertAfter(cur, i, copy))
    setAnnouncement(`Copy of module “${modules[i].title || 'Untitled'}” added after it with ${copy.lessons.length} lesson${copy.lessons.length === 1 ? '' : 's'}. Save the curriculum to keep it.`)
  }
  function moveAt(i, dir) {
    const moved = moveItem(modules, i, dir)
    if (!moved) return
    setModules(moved.list)
    setAnnouncement(`Module “${modules[i].title || 'Untitled'}” moved to position ${moved.position} of ${moved.of}.`)
  }

  // Removing lessons that learners have completed deletes those completion
  // records, so the server asks first; the editor shows exactly what is
  // affected and only resends with confirmRemoval after an explicit yes.
  const [removalConfirm, setRemovalConfirm] = useState(null)

  async function handleSaveCurriculum(confirmRemoval = false, { overwrite = false } = {}) {
    if (saving) return false
    // Batch B3: everything over a limit is listed before anything is sent;
    // nothing is cut off and the editor keeps every word.
    const problems = curriculumLimitProblems(modules)
    setLimitProblems(problems)
    if (problems.length) {
      toast.error(describeLimitProblems(problems, 'Curriculum'))
      return false
    }
    const submitted = modules
    setSaving(true)
    setSaveError(null)
    try {
      const saved = await updateAdminLearningCurriculum(programId, submitted, { confirmRemoval, expectedVersion: overwrite ? null : version })
      // New lessons get their database ids now: keep them open under the new key.
      setExpandedLessons((cur) => {
        const next = new Set(cur)
        submitted.forEach((m, mi) => (m.lessons || []).forEach((l, li) => {
          const before = lessonKey(l) || `p${mi}-${li}`
          const savedLesson = saved?.modules?.[mi]?.lessons?.[li]
          if (savedLesson?.id != null && next.has(before)) next.add(`l${savedLesson.id}`)
        }))
        return next
      })
      onSaved(saved, { submitted })
      setRemovalConfirm(null)
      setConflict(null)
      toast.success('Curriculum saved.')
      return true
    } catch (err) {
      const error = err?.response?.data?.error
      if (error?.code === 'curriculum_removal_confirmation_required') {
        setRemovalConfirm({ message: error.message, lessons: error.details?.lessons || [] })
        return false
      }
      const info = describeSaveError(err, 'saving the curriculum')
      if (info.conflict) setConflict(info.conflict)
      const message = info.fieldErrors?.limits ? `${info.message}` : info.message
      setSaveError(message)
      toast.error(message)
      return false
    } finally {
      setSaving(false)
    }
  }
  useEffect(() => {
    if (saveRef) saveRef.current = handleSaveCurriculum
  })

  async function loadNewer() {
    try {
      const fresh = await fetchAdminLearningProgram(programId)
      onSaved(fresh, { discard: true })
      setConflict(null)
      setSaveError(null)
      toast.info('The newer saved curriculum is now in the editor. Your unsaved curriculum changes were discarded.')
    } catch (err) {
      toast.error(describeSaveError(err, 'loading the curriculum').message)
    }
  }

  const duration = formatMinutes(totals.minutes)
  return (
    <Section title="Curriculum" description="Modules and lessons — a lesson references an existing Article or Resource, or carries its own text/video link. Saving here replaces the whole curriculum atomically.">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-charcoal-600" data-curriculum-totals>
          {totals.modules} module{totals.modules === 1 ? '' : 's'} · {totals.lessons} lesson{totals.lessons === 1 ? '' : 's'}
          {duration ? ` · about ${duration}` : ''}
          {totals.missingDuration && totals.lessons ? ` (${totals.missingDuration} lesson${totals.missingDuration === 1 ? '' : 's'} without a duration)` : ''}
          {totals.lessonsWithIssues ? ` · ${totals.lessonsWithIssues} need${totals.lessonsWithIssues === 1 ? 's' : ''} attention` : ''}
        </p>
        <EditorSaveStatus state={saving ? 'saving' : conflict ? 'conflict' : saveError ? 'failed' : dirty ? 'dirty' : 'saved'} detail={saveError} />
      </div>
      {totals.lessons > 0 && (
        <div className="flex flex-wrap items-center gap-2 border border-taupe-200 bg-taupe-50 p-2">
          <label className="flex items-center gap-1.5 border border-taupe-300 bg-white px-2 py-1">
            <Search size={13} aria-hidden="true" />
            <span className="sr-only">Search lessons</span>
            <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search lessons…" className="w-44 text-xs focus:outline-none" />
          </label>
          <label className="text-xs">
            <span className="sr-only">Show</span>
            <select value={filter} onChange={(e) => setFilter(e.target.value)} className="border border-taupe-300 bg-white px-2 py-1 text-xs">
              {CURRICULUM_FILTERS.map((f) => <option key={f.value} value={f.value}>{f.label}</option>)}
            </select>
          </label>
          {visibleLessons && <span className="text-xs text-charcoal-600" role="status">{visibleLessons.size} matching lesson{visibleLessons.size === 1 ? '' : 's'} · reordering is paused while filtering</span>}
          <span className="ml-auto flex gap-2">
            <button type="button" onClick={expandAll} className="text-xs font-semibold text-burgundy-600 hover:underline">Expand all</button>
            <button type="button" onClick={collapseAll} className="text-xs font-semibold text-burgundy-600 hover:underline">Collapse all lessons</button>
          </span>
        </div>
      )}
      <CurriculumJsonTools programId={programId} programTitle={programTitle} modules={modules} dirty={dirty}
        onApply={(next) => {
          setModules(next)
          setExpandedLessons(new Set())
          setAnnouncement('The imported curriculum is in the editor. Save the curriculum to keep it.')
          toast.info('Imported into the editor. Review it, then Save curriculum to keep it.')
        }} />
      <p className="sr-only" aria-live="polite" data-curriculum-announcer>{announcement}</p>
      {conflict && (
        <div role="alert" className="border border-rose-300 bg-rose-50 p-3 text-xs text-rose-800">
          <p>Someone {conflict.updatedBy ? `(${conflict.updatedBy}) ` : ''}saved a newer version of this curriculum after you opened it.</p>
          <div className="mt-2 flex flex-wrap gap-3">
            <button type="button" className="font-semibold underline" onClick={loadNewer}>Load the newer curriculum (discard my curriculum changes)</button>
            <button type="button" className="font-semibold underline" onClick={() => { if (window.confirm('Replace the newer saved curriculum with what is in this editor?')) handleSaveCurriculum(false, { overwrite: true }) }}>Keep mine and overwrite</button>
          </div>
        </div>
      )}
      <div className="space-y-4" inert={saving} aria-busy={saving}>
        {modules.map((module, i) => (
          <ModuleEditor
            key={moduleKey(module) || `p${i}`}
            module={module}
            index={i}
            expanded={!collapsedModules.has(moduleKey(module) || `p${i}`)}
            onToggle={() => toggleModule(moduleKey(module) || `p${i}`)}
            expandedLessons={expandedLessons}
            onToggleLesson={toggleLesson}
            onLessonAdded={(uid) => setExpandedLessons((cur) => new Set(cur).add(uid))}
            visibleLessons={visibleLessons}
            reorderLocked={!!visibleLessons}
            announce={setAnnouncement}
            onChange={(next) => updateAt(i, next)}
            onRemove={() => removeAt(i)}
            onDuplicate={() => duplicateModuleAt(i)}
            onMoveUp={() => moveAt(i, -1)}
            onMoveDown={() => moveAt(i, 1)}
            canMoveUp={i > 0}
            canMoveDown={i < modules.length - 1}
          />
        ))}
      </div>
      {removalConfirm && (
        <ConfirmDialog
          title="Remove lessons with learner progress?"
          description={`${removalConfirm.message} ${removalConfirm.lessons.map((l) => `“${l.title}” (${l.learnersWithProgress} learner${l.learnersWithProgress === 1 ? '' : 's'})`).join(', ')}. Enrollments, scores and certificates are kept.`}
          confirmLabel="Remove lessons"
          onConfirm={() => handleSaveCurriculum(true)}
          onCancel={() => setRemovalConfirm(null)}
        />
      )}
      <LimitProblemList problems={limitProblems} title="Not saved: shorten these first (nothing was cut off)" />
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" onClick={addModule} disabled={saving} className="btn-secondary !px-3 !py-1.5 text-xs disabled:opacity-60">
          <Plus size={13} /> Add module
        </button>
        <button type="button" onClick={() => handleSaveCurriculum(false)} disabled={saving || !!conflict || !dirty} className="btn-primary !px-3 !py-1.5 text-xs disabled:opacity-60">
          <Save size={13} /> {saving ? 'Saving curriculum…' : dirty ? 'Save curriculum' : 'Curriculum saved'}
        </button>
      </div>
    </Section>
  )
}

// Learning expansion Phase 4: this course's protected files. Stored like
// premium Resource files (never under /media); a lesson places one with a
// "Learning material" block, and learners download it through a
// short-lived link once they have access to the lesson.
function LearningMaterialsSection({ programId, materials, reload }) {
  const [file, setFile] = useState(null)
  const [title, setTitle] = useState('')
  const [busy, setBusy] = useState(false)
  const [inputKey, setInputKey] = useState(0)
  async function upload() {
    if (!file) return
    setBusy(true)
    try {
      await uploadLearningMaterial(programId, file, title)
      toast.success('Material uploaded.')
      setFile(null)
      setTitle('')
      setInputKey((k) => k + 1)
      await reload()
    } catch (err) {
      toast.error(err?.response?.data?.error?.message || 'Upload failed.')
    } finally {
      setBusy(false)
    }
  }
  async function rename(m) {
    const next = window.prompt('Material title', m.title)
    if (!next || next === m.title) return
    try {
      await renameLearningMaterial(programId, m.id, next)
      await reload()
    } catch (err) {
      toast.error(err?.response?.data?.error?.message || 'Rename failed.')
    }
  }
  async function remove(m) {
    if (!window.confirm(`Delete “${m.title}”? The file is removed permanently.`)) return
    try {
      await deleteLearningMaterial(programId, m.id)
      toast.success('Material deleted.')
      await reload()
    } catch (err) {
      toast.error(err?.response?.data?.error?.message || 'Delete failed.')
    }
  }
  return (
    <Section title="Learning materials" description="Protected PDF, Word, Excel or PowerPoint files, and MP3/M4A audio (up to 50 MB), for this course. Add one to a lesson with a “Learning material” or “Audio” block, then save the curriculum.">
      {materials.length > 0 ? (
        <ul className="divide-y divide-taupe-200 border border-taupe-200">
          {materials.map((m) => (
            <li key={m.id} className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-sm">
              <span className="min-w-0">
                <span className="font-semibold text-charcoal">{m.title}</span>{' '}
                <span className="text-xs text-charcoal-600">{m.fileFormat} · {Math.max(1, Math.round((m.fileSize || 0) / 1024))} KB · {m.lessons?.length ? `in ${m.lessons.join(', ')}` : 'not placed in a lesson'}</span>
              </span>
              <span className="flex gap-2">
                <button type="button" onClick={() => rename(m)} className="text-xs font-semibold text-burgundy-600">Rename</button>
                <button type="button" onClick={() => remove(m)} disabled={m.lessons?.length > 0} title={m.lessons?.length ? 'Remove it from its lessons first' : undefined} className="text-xs font-semibold text-burgundy-600 disabled:opacity-40">Delete</button>
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="text-xs text-charcoal-600">No materials yet.</p>
      )}
      <div className="grid gap-2 sm:grid-cols-[1fr_1fr_auto] sm:items-center">
        <input key={inputKey} type="file" accept=".pdf,.docx,.xlsx,.pptx,.mp3,.m4a" onChange={(e) => setFile(e.target.files?.[0] || null)} aria-label="Material file" className="text-xs" />
        <input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} placeholder="Title (default: file name)" aria-label="Material title" className="w-full border border-taupe-200 px-3 py-2 text-sm" />
        <button type="button" onClick={upload} disabled={!file || busy} className="btn-secondary !px-3 !py-1.5 text-xs disabled:opacity-60"><Plus size={13} /> {busy ? 'Uploading…' : 'Upload'}</button>
      </div>
      <p className="text-[11px] text-charcoal-600">Files are never public. Learners need access to the lesson; “Free preview download” on a block opens it to everyone only on a public course or a free-preview lesson.</p>
    </Section>
  )
}

// Phase 7: what completion requires and optional sequential unlocking.
// "Original rule" = every lesson, plus the final assessment if required.
const RULE_OPTIONS = [
  { key: 'requireAllLessons', label: 'Every lesson marked complete' },
  { key: 'requireLessonQuizzes', label: 'Required lesson quizzes passed' },
  { key: 'requireModuleAssessments', label: 'Required module assessments passed' },
  { key: 'requireAssignmentsSubmitted', label: 'Required assignments submitted' },
  { key: 'requireAssignmentsPassed', label: 'Required assignments passed by a reviewer' },
]
const ORIGINAL_RULES = { requireAllLessons: true, requireLessonQuizzes: false, requireModuleAssessments: false, requireAssignmentsSubmitted: false, requireAssignmentsPassed: false }

function CompletionRulesSection({ form, updateField, isNew }) {
  const rules = form.completionRules || ORIGINAL_RULES
  const changed = JSON.stringify(form.completionRules || ORIGINAL_RULES) !== JSON.stringify(form.savedCompletionRules || ORIGINAL_RULES)
  function toggle(key, checked) {
    const next = { ...rules, [key]: checked }
    if (key === 'requireAssignmentsPassed' && checked) next.requireAssignmentsSubmitted = true
    updateField('completionRules', next)
  }
  return (
    <Section title="Completion and progression" description="What learners must do to complete the course (and earn any certificate). The final assessment has its own Required switch below.">
      <fieldset className="space-y-1.5 text-sm text-charcoal">
        <legend className="sr-only">Completion requirements</legend>
        {RULE_OPTIONS.map((o) => (
          <label key={o.key} className="flex items-center gap-2">
            <input type="checkbox" checked={!!rules[o.key]} onChange={(e) => toggle(o.key, e.target.checked)} /> {o.label}
          </label>
        ))}
      </fieldset>
      {!Object.values(rules).some(Boolean) && <p className="text-xs text-burgundy-600" role="alert">Choose at least one requirement.</p>}
      {changed && !isNew && (
        <fieldset className="border border-taupe-200 bg-cream p-3 text-sm text-charcoal">
          <legend className="px-1 text-xs font-semibold uppercase tracking-wide text-charcoal-600">Learners already part-way through</legend>
          <label className="flex items-start gap-2"><input type="radio" name="rules-apply" checked={(form.completionRulesApplyTo || 'new_learners') === 'new_learners'} onChange={() => updateField('completionRulesApplyTo', 'new_learners')} className="mt-1" /> Keep them on the rules they started with (recommended). New learners get the new rules.</label>
          <label className="mt-1 flex items-start gap-2"><input type="radio" name="rules-apply" checked={form.completionRulesApplyTo === 'unfinished_learners'} onChange={() => updateField('completionRulesApplyTo', 'unfinished_learners')} className="mt-1" /> Apply the new rules to them too.</label>
          <p className="mt-1 text-xs text-charcoal-600">Learners who already completed the course are never affected, and certificates are never taken back.</p>
        </fieldset>
      )}
      <Field label="Lesson order" hint="off by default">
        <select value={form.sequentialUnlock || 'off'} onChange={(e) => updateField('sequentialUnlock', e.target.value)} aria-label="Lesson order" className={inputClass}>
          <option value="off">Open: learners can take lessons in any order</option>
          <option value="lessons">One lesson at a time: each opens after the previous one is complete</option>
          <option value="modules">One module at a time: a module opens after the previous module is complete</option>
        </select>
      </Field>
    </Section>
  )
}

export default function AdminLearningProgramEditor() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [confirmDuplicate, setConfirmDuplicate] = useState(false)
  const isNew = !id

  const [form, setForm] = useState(undefined)
  const [modules, setModules] = useState([])
  const [notFound, setNotFound] = useState(false)
  const [slugTouched, setSlugTouched] = useState(!isNew)
  const [errors, setErrors] = useState({})
  const [saving, setSaving] = useState(false)
  const [loadError, setLoadError] = useState(null)
  const [materials, setMaterials] = useState([])
  // Platform hardening Batch B4: saved copies of the course details and the
  // curriculum, their version tokens, and the per-tab safety copy.
  const userId = useSelector((st) => st.auth.user?.id)
  const [formBaseline, setFormBaseline] = useState(undefined)
  const [modulesBaseline, setModulesBaseline] = useState([])
  const [version, setVersion] = useState(null)
  const [curriculumVersion, setCurriculumVersion] = useState(null)
  const [conflict, setConflict] = useState(null)
  const [saveError, setSaveError] = useState(null)
  const [recovery, setRecovery] = useState(null)
  const [pendingNav, setPendingNav] = useState(null)
  const curriculumSaveRef = useRef(null)
  const key = useMemo(() => draftKey(userId, 'learning-program', id), [userId, id])
  const formDirty = form !== undefined && formBaseline !== undefined && !sameContent(form, formBaseline)
  const curriculumDirty = !isNew && !sameContent(modules, modulesBaseline)
  const dirty = formDirty || curriculumDirty

  function applyProgram(saved) {
    const loaded = toForm(saved)
    setFormBaseline(loaded)
    setVersion(saved.updatedAt || null)
    return loaded
  }

  function applyCurriculum(saved, { discard = false, submitted = null } = {}) {
    const loaded = modulesToForm(saved)
    setModulesBaseline(loaded)
    setCurriculumVersion(saved.curriculumVersion || null)
    setModules((cur) => (discard || !submitted || sameContent(cur, submitted) ? loaded : cur))
  }

  async function loadMaterials() {
    try {
      setMaterials(await fetchLearningMaterials(id))
    } catch {
      setMaterials([])
    }
  }

  useEffect(() => {
    if (isNew) return undefined
    let active = true
    fetchLearningMaterials(id).then((items) => active && setMaterials(items)).catch(() => active && setMaterials([]))
    return () => {
      active = false
    }
  }, [id, isNew])

  useEffect(() => {
    let active = true
    if (isNew) {
      setForm(blankForm())
      setFormBaseline(blankForm())
      const draft = loadDraft(key)
      if (draft?.form?.form && !sameContent(draft.form.form, blankForm())) setRecovery(draft)
      return
    }
    fetchAdminLearningProgram(id)
      .then((existing) => {
        if (!active) return
        if (existing) {
          const loaded = applyProgram(existing)
          setForm(loaded)
          const loadedModules = modulesToForm(existing)
          setModules(loadedModules)
          setModulesBaseline(loadedModules)
          setCurriculumVersion(existing.curriculumVersion || null)
          const draft = loadDraft(key)
          if (draft?.form && (!sameContent(draft.form.form, loaded) || !sameContent(draft.form.modules, loadedModules))) {
            setRecovery({ ...draft, newerOnServer: !!draft.baseVersion && draft.baseVersion !== `${existing.updatedAt}|${existing.curriculumVersion}` })
          }
        } else {
          setNotFound(true)
        }
      })
      .catch(() => active && setLoadError('Something went wrong loading the Learning editor. Please try again.'))
    return () => {
      active = false
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, isNew])

  // Per-tab safety copy of unsaved course details AND curriculum.
  useEffect(() => {
    if (form === undefined || recovery) return undefined
    if (!dirty) {
      clearDraft(key)
      return undefined
    }
    const t = setTimeout(() => saveDraft(key, { form, modules }, `${version}|${curriculumVersion}`), 600)
    return () => clearTimeout(t)
  }, [form, modules, dirty, key, version, curriculumVersion, recovery])

  useUnsavedChangesGuard(dirty, (href) => setPendingNav(href))

  function updateField(field, value) {
    setForm((prev) => {
      const next = { ...prev, [field]: value }
      if (field === 'title' && !slugTouched) {
        next.slug = slugify(value)
      }
      return next
    })
  }

  function toggleAudience(value) {
    setForm((prev) => ({
      ...prev,
      audience: prev.audience.includes(value) ? prev.audience.filter((a) => a !== value) : [...prev.audience, value],
    }))
  }

  const hasNoInstructor = form && !form.primaryInstructorSlug
  const productWithoutSlug = form && form.accessType === 'product' && !form.productSlug
  const externalWithoutUrl = form && form.accessType === 'external' && !form.externalUrl

  // nextStatus: undefined = keep the saved status ("Save changes").
  async function handleSave(nextStatus, { overwrite = false } = {}) {
    if (saving) return false
    nextStatus = nextStatus || formBaseline?.status || 'draft'
    if (!form.title) {
      toast.error('Give this program a title.')
      return false
    }
    const listProblem =
      listFieldProblem(form.learningOutcomes, { maxItems: LIMITS.learningOutcomes, maxLength: LIMITS.outcomeLength, label: 'Learning outcomes' }) ||
      listFieldProblem(form.skills, { maxItems: LIMITS.skills, maxLength: LIMITS.skillLength, label: "Skills you'll build" })
    if (listProblem) {
      toast.error(`${listProblem} Nothing was saved; everything you typed is still here.`)
      return false
    }
    const assessmentProblems = [
      ...blockLimitProblems(form.overview).map((p) => `Overview, ${p}`),
      ...questionProblems(form.finalAssessmentQuestions, FINAL_ASSESSMENT_MAX_QUESTIONS, 'Final assessment'),
      ...quizSettingProblems(form.finalAssessmentSettings, 'Final assessment settings'),
    ]
    if (assessmentProblems.length) {
      toast.error(describeLimitProblems(assessmentProblems, 'Course'))
      return false
    }
    if (nextStatus === 'published') {
      if (hasNoInstructor) {
        toast.error('An instructor is required before publishing.')
        return false
      }
      if (productWithoutSlug) {
        toast.error('A "product" access program must be linked to a Product before publishing.')
        return false
      }
      if (externalWithoutUrl) {
        toast.error('An "external" access program needs an external URL before publishing.')
        return false
      }
    }
    setErrors({})
    setSaving(true)

    // The form goes to the API helper as-is: programFormToPayload()
    // (api/learning.js) is the only form -> payload mapping.
    const payload = { ...form, status: nextStatus }
    const submitted = form

    setSaveError(null)
    try {
      const saved = isNew ? await createAdminLearningProgram(payload) : await updateAdminLearningProgram(id, payload, overwrite ? null : version)
      const changed = formBaseline?.status !== saved.status
      toast.success(changed || isNew ? `Course saved as ${saved.status}.` : 'Course details saved.')
      if (isNew) {
        clearDraft(key)
        setFormBaseline(form)
        navigate(`/admin/learning/${saved.id}`)
        return true
      }
      const savedForm = applyProgram(saved)
      // Only adopt the server's copy if nothing was typed while saving; the
      // curriculum is saved separately and is never touched here.
      setForm((current) => (sameContent(current, submitted) ? savedForm : { ...current, status: savedForm.status }))
      setConflict(null)
      return true
    } catch (err) {
      const info = describeSaveError(err, 'saving this course')
      const field = info.fieldErrors ? Object.entries(info.fieldErrors)[0] : null
      const message = field ? `${info.message} ${field[0]}: ${field[1]}` : info.message
      if (info.conflict) setConflict(info.conflict)
      setSaveError(message)
      toast.error(message)
      return false
    } finally {
      setSaving(false)
    }
  }

  async function loadNewerDetails() {
    try {
      const fresh = await fetchAdminLearningProgram(id)
      setForm(applyProgram(fresh))
      setConflict(null)
      setSaveError(null)
      toast.info('The newer saved course details are now in the editor. Your unsaved course-detail changes were discarded; curriculum edits are kept.')
    } catch (err) {
      toast.error(describeSaveError(err, 'loading the course').message)
    }
  }

  if (loadError) return <EmptyState title="Couldn't load the Learning editor" description={loadError} />
  if (notFound) return <EmptyState title="Learning program not found" description="This program may have been deleted or the URL is incorrect." />
  if (form === undefined) return <PageLoader />
  const savedStatus = formBaseline?.status || form.status

  return (
    <div>
      {recovery && (
        <div role="alert" className="mb-4 border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900">
          <p className="font-semibold">Unsaved changes from {new Date(recovery.savedAt).toLocaleString()} were found in this browser tab.</p>
          {recovery.newerOnServer && <p className="mt-1">The course has been saved since then; restoring will replace those newer changes when you save.</p>}
          <div className="mt-2 flex flex-wrap gap-3">
            <button type="button" className="font-semibold underline" onClick={() => {
              setForm((cur) => ({ ...cur, ...recovery.form.form, status: cur.status }))
              if (!isNew && Array.isArray(recovery.form.modules)) setModules(ensureKeys(recovery.form.modules))
              setRecovery(null)
              toast.info('Unsaved changes restored. Review them, then save the course details and the curriculum.')
            }}>Restore my unsaved changes</button>
            <button type="button" className="font-semibold underline" onClick={() => { clearDraft(key); setRecovery(null) }}>Discard them</button>
          </div>
        </div>
      )}
      {confirmDuplicate && (
        <ConfirmDialog
          danger={false}
          title="Duplicate this course?"
          description={`Creates a new draft course from the SAVED version${dirty ? ' (your unsaved changes are not included)' : ''}: text, curriculum, assessments, topics, instructors and cover. Learners, progress, attempts, submissions, certificates, purchases, prices, access and certificate settings are never copied. Uploaded files arrive as placeholders to replace.`}
          confirmLabel="Create draft copy"
          onCancel={() => setConfirmDuplicate(false)}
          onConfirm={async () => {
            setConfirmDuplicate(false)
            try {
              const created = await duplicateCourse(id)
              const n = created.summary?.placeholders || 0
              toast.success(`Draft copy created${n ? ` with ${n} file placeholder${n === 1 ? '' : 's'} to replace` : ''}.`)
              navigate(`/admin/learning/${created.program.id}`)
            } catch (err) {
              toast.error(describeSaveError(err, 'duplicating the course').message)
            }
          }}
        />
      )}
      <AdminPageHeader
        title={isNew ? 'New Learning Program' : `Edit: ${form.title || 'Untitled'}`}
        description="Public URL: womenshapingfutures.org/learning/{slug}"
        actions={
          <>
            <StatusBadge status={form.status} />
            {!isNew && (form.accessType === 'free' || form.accessType === 'circle_only') && (
              <Link to={`/admin/learning/${id}/enrollments`} className="btn-secondary !px-4 !py-2 text-xs">
                <Users size={14} /> Enrollments
              </Link>
            )}
            {!isNew && (
              <Link to={`/admin/learning/${id}/submissions`} className="btn-secondary !px-4 !py-2 text-xs">
                <ClipboardList size={14} /> Submissions
              </Link>
            )}
            {!isNew && (
              <button type="button" onClick={() => setConfirmDuplicate(true)} className="btn-secondary !px-4 !py-2 text-xs" data-duplicate-course>
                <Copy size={14} /> Duplicate course
              </button>
            )}
            {!isNew && form.slug && (
              <a href={`/learning/${form.slug}`} target="_blank" rel="noreferrer" className="btn-secondary !px-4 !py-2 text-xs">
                <Eye size={14} /> Preview
              </a>
            )}
          </>
        }
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
        <div className="space-y-6">
          <Section title="Basic information">
            <Field label="Title">
              <input value={form.title} onChange={(e) => updateField('title', e.target.value)} className={inputClass} />
            </Field>
            <Field label="Slug" hint={`public URL: womenshapingfutures.org/learning/${form.slug || 'your-slug'}`}>
              <input
                value={form.slug}
                onChange={(e) => {
                  setSlugTouched(true)
                  updateField('slug', slugify(e.target.value))
                }}
                className={`${inputClass} ${errors.slug ? 'border-rose-500' : ''}`}
              />
            </Field>
            <Field label="Subtitle" hint="optional">
              <input value={form.subtitle} onChange={(e) => updateField('subtitle', e.target.value)} className={inputClass} />
            </Field>
            <Field label="Short description" hint="shown on program cards">
              <textarea rows={2} value={form.shortDescription} onChange={(e) => updateField('shortDescription', e.target.value)} className={inputClass} />
            </Field>
            <Field label="Program type">
              <select value={form.programType} onChange={(e) => updateField('programType', e.target.value)} className={inputClass}>
                {PROGRAM_TYPES.map((t) => (
                  <option key={t.value} value={t.value}>{t.label}</option>
                ))}
              </select>
            </Field>
            <Field label="Primary format" hint="describes the course on its card and page — it never limits which lessons or blocks you can add">
              <select value={form.primaryFormat} onChange={(e) => updateField('primaryFormat', e.target.value)} aria-label="Primary format" className={inputClass}>
                {PRIMARY_FORMATS.map((f) => (
                  <option key={f.value} value={f.value}>{f.label}</option>
                ))}
                <option value="audio">Audio-based</option>
              </select>
            </Field>
          </Section>

          <Section title="Overview" description="Structure the content however makes sense — you decide the headings.">
            <ArticleBlockEditor blocks={form.overview} onChange={(v) => updateField('overview', v)} />
          </Section>

          <Section title="Outcomes, skills & level" description="What learners will be able to do. Shown near the top of the course page.">
            <Field label="Difficulty level">
              <select value={form.difficultyLevel} onChange={(e) => updateField('difficultyLevel', e.target.value)} className={inputClass}>
                <option value="">— None —</option>
                {DIFFICULTY_LEVELS.map((d) => (
                  <option key={d} value={d}>{d.replace('_', ' ')}</option>
                ))}
              </select>
            </Field>
            <Field label="Audience">
              <div className="flex flex-wrap gap-3">
                {AUDIENCE_TYPES.map((a) => (
                  <label key={a} className="flex items-center gap-1.5 text-sm text-charcoal-600">
                    <input type="checkbox" checked={form.audience.includes(a)} onChange={() => toggleAudience(a)} />
                    {a.replace('_', ' ')}
                  </label>
                ))}
              </div>
            </Field>
            <Field label="Topics">
              <EntitySelect multiple value={form.topicSlugs} onChange={(v) => updateField('topicSlugs', v)} loadOptions={searchTopics} placeholder="Add a topic…" />
            </Field>
            <LineListField label="Learning outcomes" hint="one per line" value={form.learningOutcomes} onChange={(v) => updateField('learningOutcomes', v)} maxItems={LIMITS.learningOutcomes} maxLength={LIMITS.outcomeLength} />
            <LineListField label="Skills you'll build" hint="one per line, short labels (e.g. Boundary setting)" value={form.skills} onChange={(v) => updateField('skills', v)} maxItems={LIMITS.skills} maxLength={LIMITS.skillLength} />
            <LineListField label="Prerequisites" hint="one per line, optional — never fabricated" value={form.prerequisites} onChange={(v) => updateField('prerequisites', v)} rows={2} />
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <Field label="Duration" hint="optional">
                <input type="number" min="1" value={form.durationValue} onChange={(e) => updateField('durationValue', e.target.value)} className={inputClass} />
              </Field>
              <Field label="Duration unit">
                <select value={form.durationUnit} onChange={(e) => updateField('durationUnit', e.target.value)} className={inputClass}>
                  <option value="">— None —</option>
                  {DURATION_UNITS.map((u) => (
                    <option key={u} value={u}>{u}</option>
                  ))}
                </select>
              </Field>
            </div>
          </Section>

          <Section title="Instructors" description="Reuses Author — the existing public byline/contributor identity.">
            <Field label="Primary instructor">
              <EntitySelect value={form.primaryInstructorSlug} onChange={(v) => updateField('primaryInstructorSlug', v)} loadOptions={searchAuthors} placeholder="Search authors…" />
            </Field>
            {hasNoInstructor && <p className="text-xs text-amber-700">An instructor is required before publishing.</p>}
            <Field label="Co-instructors" hint="optional">
              <EntitySelect multiple value={form.coInstructorSlugs} onChange={(v) => updateField('coInstructorSlugs', v)} loadOptions={searchAuthors} placeholder="Add a co-instructor…" />
            </Field>
            <Field label="Provider organization" hint="optional — a partner Organization; leave blank for WSF as provider">
              <EntitySelect value={form.providerOrganizationSlug} onChange={(v) => updateField('providerOrganizationSlug', v)} loadOptions={searchOrganizations} placeholder="Search organizations…" />
            </Field>
          </Section>

          <Section title="Delivery" description="Live/cohort sessions are represented via linked Events — no duplicated dates here.">
            <Field label="Delivery mode">
              <select value={form.deliveryMode} onChange={(e) => updateField('deliveryMode', e.target.value)} className={inputClass}>
                {DELIVERY_MODES.map((d) => (
                  <option key={d.value} value={d.value}>{d.label}</option>
                ))}
              </select>
            </Field>
            <Field label="Linked events" hint="upcoming live sessions / cohorts">
              <EntitySelect multiple value={form.eventSlugs} onChange={(v) => updateField('eventSlugs', v)} loadOptions={searchEvents} placeholder="Add an event…" />
            </Field>
          </Section>

          {!isNew && (
            <LearningMaterialsContext.Provider value={{ programId: id, materials }}>
              <LearningMaterialsSection programId={id} materials={materials} reload={loadMaterials} />
              <CurriculumEditor programId={id} programTitle={form.title} modules={modules} setModules={setModules} dirty={curriculumDirty} version={curriculumVersion}
                saveRef={curriculumSaveRef}
                onSaved={(saved, opts) => applyCurriculum(saved, opts)} />
            </LearningMaterialsContext.Provider>
          )}
          {isNew && (
            <Section title="Curriculum">
              <p className="text-sm text-charcoal-600/70">Save this program as a draft first to start adding modules and lessons.</p>
            </Section>
          )}

          <CompletionRulesSection form={form} updateField={updateField} isNew={isNew} />

          <Section title="Access">
            <Field label="Access type">
              <select value={form.accessType} onChange={(e) => updateField('accessType', e.target.value)} className={inputClass}>
                {ACCESS_TYPES.map((a) => (
                  <option key={a.value} value={a.value}>{a.label}</option>
                ))}
              </select>
            </Field>
            {form.accessType === 'free' && (
              <fieldset className="space-y-2">
                <legend className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">Who can read the lessons</legend>
                <label className="flex items-start gap-2 text-sm text-charcoal">
                  <input type="radio" name="registration" className="mt-1" checked={form.registrationRequired !== false} onChange={() => updateField('registrationRequired', true)} />
                  <span><span className="font-semibold">Free with a free account</span> — visitors see the course page, curriculum and free previews; lessons open after they register and enroll. No payment.</span>
                </label>
                <label className="flex items-start gap-2 text-sm text-charcoal">
                  <input type="radio" name="registration" className="mt-1" checked={form.registrationRequired === false} onChange={() => updateField('registrationRequired', false)} />
                  <span><span className="font-semibold">Public</span> — anyone can read every lesson without an account; signing in only adds progress tracking and certificates.</span>
                </label>
              </fieldset>
            )}
            {form.accessType === 'product' && (
              <>
                <Field label="Linked product" hint="Product remains the source of truth for pricing">
                  <EntitySelect value={form.productSlug} onChange={(v) => updateField('productSlug', v)} loadOptions={searchProducts} placeholder="Search products…" />
                </Field>
                {productWithoutSlug && <p className="text-xs text-amber-700">A Product must be linked before publishing.</p>}
                <Field label="Checkout" hint="the server only allows purchase-first for WSF-owned courses linked to an active, priced digital Product">
                  <select value={form.checkoutMode} onChange={(e) => updateField('checkoutMode', e.target.value)} className="w-full max-w-md border border-taupe-300 px-3 py-2 text-sm">
                    <option value="account">Account required — learners sign in, then pay</option>
                    <option value="purchase_first">Purchase first — pay with an email, activate an account afterwards</option>
                  </select>
                </Field>
              </>
            )}
            {form.accessType === 'external' && (
              <>
                <Field label="External enrollment URL">
                  <input value={form.externalUrl} onChange={(e) => updateField('externalUrl', e.target.value)} placeholder="https://…" className={inputClass} />
                </Field>
                {externalWithoutUrl && <p className="text-xs text-amber-700">An external URL is required before publishing.</p>}
              </>
            )}
            {form.accessType === 'circle_only' && (
              <p className="text-xs text-charcoal-600/70">
                No Product or external URL needed — access is granted by an active WSF Circle membership
                (checked automatically). Circle membership pricing lives in the Circle Plan, not here.
              </p>
            )}
            <Field label="WSF Lifetime" hint="who gets this course with WSF Lifetime">
              <select value={form.lifetimeAccess} onChange={(e) => updateField('lifetimeAccess', e.target.value)} className={inputClass} aria-describedby="lifetime-access-help">
                <option value="default">Use default</option>
                <option value="included">Included</option>
                <option value="excluded">Excluded</option>
              </select>
              <p id="lifetime-access-help" className="mt-1 text-xs text-charcoal-600/80">{lifetimeAccessExplanation(form)}</p>
            </Field>
          </Section>

          <Section
            title="Certificate"
            description="When enabled, eligible learners automatically receive a WSF Certificate of Completion after completing the program. External/partner programs do not receive WSF certificates. A Certificate of Completion confirms completion only; it is not an accreditation or qualification."
          >
            <label className="flex items-center gap-2 text-sm text-charcoal">
              <input type="checkbox" checked={form.certificateEnabled} onChange={(e) => updateField('certificateEnabled', e.target.checked)} />
              Issue Certificate of Completion
            </label>
            {form.certificateEnabled && (form.accessType === 'external' || form.providerOrganizationSlug) && (
              <p className="text-xs text-amber-700">Certificates are not issued for external or partner-provided programs, so none will be issued for this program.</p>
            )}
            {form.certificateEnabled && (
              <>
                <Field label="Certificate title" hint="defaults to “Certificate of Completion”">
                  <input value={form.certificateTitle} onChange={(e) => updateField('certificateTitle', e.target.value)} maxLength={120} placeholder="Certificate of Completion" className={inputClass} />
                </Field>
                <Field label="Signatory name" hint="optional">
                  <input value={form.certificateSignatoryName} onChange={(e) => updateField('certificateSignatoryName', e.target.value)} maxLength={120} className={inputClass} />
                </Field>
                <Field label="Signatory title" hint="optional">
                  <input value={form.certificateSignatoryTitle} onChange={(e) => updateField('certificateSignatoryTitle', e.target.value)} maxLength={120} className={inputClass} />
                </Field>
                <p className="text-xs text-charcoal-600/70">
                  Changes apply to certificates issued from now on. Issued certificates keep their original details.{' '}
                  <Link to="/admin/learning/certificates" className="font-semibold text-burgundy-600 hover:underline">Manage certificates</Link>
                </p>
              </>
            )}
          </Section>

          <Section
            title="Final assessment (optional)"
            description="An end-of-course assessment. Lesson quizzes and module assessments are added in the curriculum; knowledge checks inside lessons never block progress."
          >
            <QuestionListEditor questions={form.finalAssessmentQuestions} onChange={(v) => updateField('finalAssessmentQuestions', v)} max={25} />
            {form.finalAssessmentQuestions.length > 0 && (
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="flex items-center gap-2 text-sm text-charcoal">
                  <input type="checkbox" checked={form.finalAssessmentRequired} onChange={(e) => updateField('finalAssessmentRequired', e.target.checked)} />
                  Required to complete the course (and earn any certificate)
                </label>
                <Field label="Passing score (%)">
                  <input type="number" min={1} max={100} value={form.finalAssessmentPassingScore} onChange={(e) => updateField('finalAssessmentPassingScore', e.target.value)} className={inputClass} />
                </Field>
              </div>
            )}
            {form.finalAssessmentQuestions.length > 0 && (
              <AssessmentSettingsFields
                value={form.finalAssessmentSettings}
                onChange={(settings) => updateField('finalAssessmentSettings', settings)}
                showRequired={false}
                showPassingScore={false}
                idPrefix="final-assessment"
              />
            )}
          </Section>

          <Section title="Media">
            <MediaPicker label="Hero image" aspect={4 / 3} value={form.heroMedia} onChange={(media) => updateField('heroMedia', media)} />
          </Section>

          <Section title="Related content" description="Link relevant Articles/Resources — never auto-related.">
            <Field label="Related articles">
              <EntitySelect multiple value={form.relatedArticleSlugs} onChange={(v) => updateField('relatedArticleSlugs', v)} loadOptions={searchArticles} placeholder="Add a related article…" />
            </Field>
            <Field label="Related resources">
              <EntitySelect multiple value={form.relatedResourceSlugs} onChange={(v) => updateField('relatedResourceSlugs', v)} loadOptions={searchResources} placeholder="Add a related resource…" />
            </Field>
          </Section>

          <Section title="SEO">
            <Field label="SEO title" hint="falls back to the program title">
              <input value={form.seoTitle} onChange={(e) => updateField('seoTitle', e.target.value)} className={inputClass} />
            </Field>
            <Field label="Meta description" hint="falls back to the short description">
              <textarea rows={2} value={form.seoDescription} onChange={(e) => updateField('seoDescription', e.target.value)} className={inputClass} />
            </Field>
            <Field label="Canonical URL" hint="only set this if republished from elsewhere">
              <input value={form.seoCanonical} onChange={(e) => updateField('seoCanonical', e.target.value)} placeholder="https://…" className={inputClass} />
            </Field>
            <MediaPicker label="Social / OG image" aspect={1.91 / 1} value={form.seoOgMedia} onChange={(media) => updateField('seoOgMedia', media)} />
          </Section>
        </div>

        <div className="space-y-4">
          <div className="border border-taupe-200 bg-white p-5">
            <p className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">Publishing</p>
            {/* Batch B4: "Save draft" used to take a published course offline
                on every save, and the status menu here was ignored by every
                button. Saving now keeps the status; status changes are their
                own, confirmed actions. */}
            <div className="mt-2 space-y-1">
              <EditorSaveStatus
                state={saving ? 'saving' : conflict ? 'conflict' : saveError ? 'failed' : formDirty || isNew ? 'dirty' : 'saved'}
                lastSavedAt={!isNew ? version : null}
                detail={saveError}
              />
              {curriculumDirty && <p className="text-xs font-semibold text-amber-700">The curriculum has unsaved changes: use Save curriculum.</p>}
            </div>
            <p className="mt-2 text-xs text-charcoal-600">
              Status: <strong>{savedStatus}</strong>{savedStatus === 'published' ? ' (live on the site)' : ' (not visible to learners)'}
            </p>
            {conflict && (
              <div role="alert" className="mt-2 border border-rose-300 bg-rose-50 p-3 text-xs text-rose-800">
                <p>Someone {conflict.updatedBy ? `(${conflict.updatedBy}) ` : ''}saved newer course details after you opened them.</p>
                <div className="mt-2 flex flex-wrap gap-3">
                  <button type="button" className="font-semibold underline" onClick={loadNewerDetails}>Load the newer details (discard mine)</button>
                  <button type="button" className="font-semibold underline" onClick={() => { if (window.confirm('Replace the newer saved course details with what is in this editor?')) handleSave(undefined, { overwrite: true }) }}>Keep mine and overwrite</button>
                </div>
              </div>
            )}

            <div className="mt-4 space-y-2">
              {isNew ? (
                <>
                  <button type="button" onClick={() => handleSave('draft')} disabled={saving} className="btn-secondary w-full !py-2 text-xs disabled:opacity-60">
                    <Save size={13} /> {saving ? 'Saving…' : 'Save draft'}
                  </button>
                  <button type="button" onClick={() => handleSave('published')} disabled={saving} className="btn-primary w-full !py-2 text-xs disabled:opacity-60">
                    Publish
                  </button>
                </>
              ) : (
                <>
                  <button type="button" onClick={() => handleSave()} disabled={saving || !formDirty || !!conflict} className="btn-primary w-full !py-2 text-xs disabled:opacity-60">
                    <Save size={13} /> {saving ? 'Saving…' : formDirty ? 'Save changes' : 'Course details saved'}
                  </button>
                  {savedStatus !== 'published' && (
                    <button type="button" onClick={() => handleSave('published')} disabled={saving || !!conflict} className="btn-secondary w-full !py-2 text-xs disabled:opacity-60">
                      {formDirty ? 'Save and publish' : 'Publish'}
                    </button>
                  )}
                  {savedStatus === 'published' && (
                    <button type="button" onClick={() => { if (window.confirm('Take this course offline? Learners and visitors will no longer see it until it is published again. Enrollments and progress are kept.')) handleSave('draft') }} disabled={saving || !!conflict} className="w-full py-2 text-xs font-semibold text-charcoal-600 hover:underline disabled:opacity-60">
                      {formDirty ? 'Save and switch to draft (take offline)' : 'Switch to draft (take offline)'}
                    </button>
                  )}
                  {savedStatus !== 'archived' && (
                    <button type="button" onClick={() => { if (window.confirm('Archive this course? It is removed from the catalogue; enrollments, progress and certificates are kept.')) handleSave('archived') }} disabled={saving || !!conflict} className="btn-secondary w-full !py-2 text-xs disabled:opacity-60">
                      <Archive size={13} /> Archive
                    </button>
                  )}
                </>
              )}
            </div>
          </div>

          <div className="border border-taupe-200 bg-white p-5">
            <label className="flex items-center gap-2 text-sm text-charcoal-600">
              <input type="checkbox" checked={form.featured} onChange={(e) => updateField('featured', e.target.checked)} />
              Featured
            </label>
          </div>

          <Link to="/admin/learning" className="block text-center text-xs font-semibold text-charcoal-600 hover:text-burgundy-600">
            &larr; Back to all learning programs
          </Link>
        </div>
      </div>
      <UnsavedChangesDialog
        open={!!pendingNav}
        saving={saving}
        canSave={!conflict}
        description={curriculumDirty && formDirty ? 'The course details and the curriculum both have unsaved changes.' : curriculumDirty ? 'The curriculum has unsaved changes.' : undefined}
        onCancel={() => setPendingNav(null)}
        onDiscard={() => {
          const target = pendingNav
          clearDraft(key)
          setFormBaseline(form)
          setModulesBaseline(modules)
          setPendingNav(null)
          navigate(target)
        }}
        onSave={async () => {
          const target = pendingNav
          if (formDirty && !(await handleSave())) return
          if (curriculumDirty && !(await curriculumSaveRef.current?.())) return
          setPendingNav(null)
          if (!isNew) navigate(target)
        }}
      />
    </div>
  )
}
