import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import { toast } from 'react-toastify'
import { ArrowLeft, ArrowRight, BookOpen, CheckCircle2, Circle, ExternalLink, FileText, ListTree } from 'lucide-react'
import useCourse from '../hooks/useCourse'
import { fetchMediaPositions, recordLessonVisit } from '../api/learningEnrollments'
import useSeo from '../hooks/useSeo'
import { trackEvent } from '../utils/analytics'
import { LESSON_TYPE_LABEL, currentModuleIndex, formatMinutes, lessonNeighbors } from '../utils/learning'
import ArticleContent from '../components/article/ArticleContent'
import { LEARNING_RENDERERS } from '../components/learning/learningRenderers'
import AssessmentRunner from '../components/learning/AssessmentRunner'
import useAssessmentStates, { findState } from '../components/learning/useAssessmentStates'
import CourseCurriculum from '../components/learning/CourseCurriculum'
import CourseProgress from '../components/learning/CourseProgress'
import CompletionChecklist from '../components/learning/CompletionChecklist'
import Breadcrumb from '../components/ui/Breadcrumb'
import PageLoader from '../components/ui/PageLoader'
import EmptyState from '../components/ui/EmptyState'
import VideoEmbed from '../components/ui/VideoEmbed'
import NotFoundPage from './NotFoundPage'

function LinkedLesson({ lesson }) {
  // Lessons that point at existing WSF content keep it in one place: the
  // lesson introduces it and links to it, never a copy.
  if (lesson.article) {
    return (
      <Link to={`/${lesson.article.slug}`} className="mt-8 flex items-start gap-4 rounded-card border border-taupe-200 bg-white p-5 hover:border-burgundy-500">
        <FileText size={20} aria-hidden="true" className="mt-1 shrink-0 text-plum-600" />
        <span>
          <span className="block text-xs font-semibold uppercase tracking-[0.14em] text-charcoal-600">Read the article</span>
          <span className="mt-1 block font-serif text-xl font-semibold text-charcoal">{lesson.article.title}</span>
        </span>
      </Link>
    )
  }
  if (lesson.lessonType === 'resource' && lesson.resource) {
    return (
      <Link to={`/resources/${lesson.resource.slug}`} className="mt-8 flex items-start gap-4 rounded-card border border-taupe-200 bg-cream p-5 hover:border-burgundy-500">
        <BookOpen size={20} aria-hidden="true" className="mt-1 shrink-0 text-plum-600" />
        <span>
          <span className="block text-xs font-semibold uppercase tracking-[0.14em] text-charcoal-600">Open the resource</span>
          <span className="mt-1 block font-serif text-xl font-semibold text-charcoal">{lesson.resource.name}</span>
        </span>
      </Link>
    )
  }
  if (lesson.lessonType === 'external_link' && lesson.externalUrl) {
    return (
      <a href={lesson.externalUrl} target="_blank" rel="noopener noreferrer" className="mt-8 inline-flex items-center gap-2 font-semibold text-burgundy-600 hover:underline">
        Open the linked page <ExternalLink size={16} aria-hidden="true" />
      </a>
    )
  }
  return null
}

function LessonBody({ lesson, enrollmentId, assessments, onAssessmentFinished }) {
  const video = lesson.lessonType === 'video' || lesson.lessonType === 'recording'
  // Phase 5: saved listening positions (protected audio only, enrolled learners).
  const hasAudio = (lesson.content || []).some((b) => b?.type === 'audio' && b.source === 'upload')
  const [positions, setPositions] = useState({ key: null, values: {} })
  const key = enrollmentId && hasAudio ? `${enrollmentId}:${lesson.id}` : null
  useEffect(() => {
    if (!key) return undefined
    let active = true
    fetchMediaPositions(enrollmentId, lesson.id).then((values) => active && setPositions({ key, values })).catch(() => {})
    return () => {
      active = false
    }
  }, [key, enrollmentId, lesson.id])
  const mediaPositions = positions.key === key ? positions.values : {}
  return (
    <>
      {video && lesson.externalUrl && (
        <div className="mt-8">
          <VideoEmbed
            title={lesson.title}
            url={lesson.externalUrl}
            embedUrl={lesson.embedUrl}
            provider={lesson.videoProvider}
            transcript={lesson.transcript}
            captionsUrl={lesson.captionsUrl}
            thumbnail={lesson.thumbnail}
          />
        </div>
      )}
      {lesson.content?.length > 0 && (
        <div className="mt-6">
          <ArticleContent variant="article" blocks={lesson.content} extraRenderers={LEARNING_RENDERERS} rendererProps={{ lessonId: lesson.id, enrollmentId, mediaPositions, assessments, onAssessmentFinished }} />
        </div>
      )}
      <LinkedLesson lesson={lesson} />
      {video && lesson.resource && (
        <Link to={`/resources/${lesson.resource.slug}`} className="mt-6 inline-block font-semibold text-burgundy-600 hover:underline">
          Slides and handout: {lesson.resource.name}
        </Link>
      )}
    </>
  )
}

function LockedLesson({ program, signedIn, enrollReturn }) {
  // The server sent no body for this lesson: the viewer needs to enroll
  // (or buy / join, for premium and Circle courses) first.
  const free = program.accessType === 'free'
  return (
    <div className="mt-8 rounded-card border border-taupe-200 bg-cream p-6" role="region" aria-label="Locked lesson">
      <p className="font-serif text-xl font-semibold text-charcoal">
        {free ? 'This lesson is part of a free course.' : 'This lesson opens once you have access to the course.'}
      </p>
      <p className="mt-2 text-sm text-charcoal-600">
        {free
          ? signedIn
            ? 'Enroll for free on the course page to read every lesson and save your progress.'
            : 'Create a free account (or sign in) to enroll. No payment is needed.'
          : 'See what’s included and how to get access on the course page.'}
      </p>
      {free && !signedIn ? (
        <div className="mt-4 flex flex-wrap gap-3">
          <Link to="/register" state={{ from: enrollReturn }} className="btn-primary">Create a free account</Link>
          <Link to="/login" state={{ from: enrollReturn }} className="btn-secondary">Sign in</Link>
        </div>
      ) : (
        <Link to={enrollReturn} className="btn-primary mt-4">{free ? 'Enroll for free' : 'Go to the course'}</Link>
      )}
    </div>
  )
}

export default function LearningLessonPage() {
  const { slug, lessonId } = useParams()
  const navigate = useNavigate()
  const location = useLocation()
  const course = useCourse(slug)
  const { program, error, enrollment, modules, canReadLessons, canReadLesson, signedIn } = course
  const [saving, setSaving] = useState(false)
  const neighbors = lessonNeighbors(modules, lessonId)
  const lesson = neighbors.current?.lesson || null
  // Resume point: an enrolled learner opening a lesson they can read. This
  // only remembers the position; completion stays an explicit action.
  const visitEnrollmentId = enrollment?.status === 'active' && canReadLessons ? enrollment.id : null
  const visitLessonId = lesson?.id ?? null
  useEffect(() => {
    if (visitEnrollmentId && visitLessonId) recordLessonVisit(visitEnrollmentId, visitLessonId)
  }, [visitEnrollmentId, visitLessonId])
  const assessmentStates = useAssessmentStates(visitEnrollmentId)

  useSeo(
    program
      ? {
          title: `${lesson?.title ? `${lesson.title} · ` : ''}${program.title} | WSF Learning`,
          canonical: `https://womenshapingfutures.org/learning/${program.slug}`,
          robots: 'noindex, follow',
        }
      : {},
  )

  if (error) return <div className="container-editorial py-20"><EmptyState title="Couldn't load this lesson" description={error} /></div>
  if (program === undefined) return <PageLoader />
  if (program === null) return <NotFoundPage />
  if (!neighbors.current) return <NotFoundPage />

  const completedIds = enrollment?.status === 'active' ? enrollment.completedLessonIds : []
  // Phase 6: a module's assessment sits after its last lesson.
  const moduleLessons = neighbors.current.module.lessons || []
  const moduleAssessment = moduleLessons.length && moduleLessons[moduleLessons.length - 1].id === lesson.id && neighbors.current.module.assessment?.questionCount
    ? neighbors.current.module.assessment : null
  function afterAssessment(updated) {
    if (updated) course.setEnrollment(updated)
    assessmentStates.reload()
  }
  const isComplete = completedIds.includes(lesson.id)
  const tracking = enrollment?.status === 'active'
  const lessonUrl = (id) => `/learning/${program.slug}/lessons/${id}`
  const moduleLabel = `Module ${neighbors.current.moduleIndex + 1}`
  const readable = canReadLesson(lesson)
  const previewOnly = readable && !canReadLessons
  // After sign-in/registration, come back to the course and finish the free
  // enrollment there (LearningProgramDetailPage reads ?enroll=1 once).
  const enrollReturn = `/learning/${program.slug}${program.accessType === 'free' ? '?enroll=1' : ''}`

  async function toggleComplete() {
    setSaving(true)
    try {
      const updated = await course.setLessonComplete(lesson.id, !isComplete)
      if (!isComplete) {
        trackEvent('learning_lesson_completed', { programSlug: program.slug, lessonId: lesson.id })
        if (updated?.completedAt && !enrollment.completedAt) {
          trackEvent('learning_program_completed', { programSlug: program.slug })
          toast.success('Course complete. Well done!')
          navigate(`/learning/${program.slug}`)
        }
      }
    } catch {
      toast.error('Something went wrong. Please try again.')
    } finally {
      setSaving(false)
    }
  }

  async function startTracking() {
    try {
      await course.enroll()
      trackEvent('learning_enrollment_started', { programSlug: program.slug })
    } catch (err) {
      toast.error(err?.response?.data?.error?.message || 'Something went wrong. Please try again.')
    }
  }

  const curriculum = (onNavigate) => (
    <CourseCurriculum
      variant="sidebar"
      programSlug={program.slug}
      modules={modules}
      completedIds={completedIds}
      currentLessonId={lesson.id}
      canReadLessons={canReadLessons}
      canReadLesson={canReadLesson}
      openModuleIndex={neighbors.current.moduleIndex ?? currentModuleIndex(modules, completedIds)}
      onNavigate={onNavigate}
    />
  )

  return (
    <div>
      <div className="container-editorial pt-6">
        <Breadcrumb items={[{ label: 'Learning', to: '/learning' }, { label: program.title, to: `/learning/${program.slug}` }, { label: lesson.title }]} />
      </div>

      <div className="container-editorial grid grid-cols-1 gap-10 pb-20 pt-6 lg:grid-cols-[minmax(0,1fr)_320px] xl:gap-14">
        <article className="min-w-0 max-w-[720px]">
          {/* Mobile/tablet: compact progress + collapsible course outline. */}
          <div className="mb-6 space-y-3 lg:hidden">
            {tracking && <CourseProgress enrollment={enrollment} compact />}
            {tracking && <CompletionChecklist enrollment={enrollment} compact />}
            <details className="group rounded-card border border-taupe-200 bg-white">
              <summary className="flex cursor-pointer list-none items-center justify-between gap-3 px-4 py-3 text-sm font-semibold text-charcoal [&::-webkit-details-marker]:hidden">
                <span className="inline-flex items-center gap-2"><ListTree size={16} aria-hidden="true" /> Course content</span>
                <span className="text-xs font-normal text-charcoal-600">Lesson {neighbors.position} of {neighbors.total}</span>
              </summary>
              <div className="border-t border-taupe-200 px-3 py-2">
                {curriculum((e) => e.currentTarget.closest('details')?.removeAttribute('open'))}
              </div>
            </details>
          </div>

          <p className="text-xs font-semibold uppercase tracking-[0.14em] text-burgundy-600">
            {moduleLabel} · {neighbors.current.module.title}
          </p>
          <h1 className="mt-3 font-serif text-3xl font-semibold leading-tight text-charcoal sm:text-[2.5rem]">{lesson.title}</h1>
          <p className="mt-3 text-sm text-charcoal-600">
            {[`Lesson ${neighbors.position} of ${neighbors.total}`, LESSON_TYPE_LABEL[lesson.lessonType], formatMinutes(lesson.durationMinutes)].filter(Boolean).join(' · ')}
          </p>
          {lesson.summary && <p className="mt-5 text-xl leading-relaxed text-charcoal-600">{lesson.summary}</p>}

          {previewOnly && (
            <p className="mt-6 inline-flex items-center gap-2 rounded-control bg-blush-50 px-3 py-1.5 text-xs font-semibold uppercase tracking-wide text-burgundy-700">
              Free preview
            </p>
          )}
          {readable ? (
            <>
              <LessonBody lesson={lesson} enrollmentId={visitEnrollmentId} assessments={assessmentStates.items} onAssessmentFinished={afterAssessment} />
              {moduleAssessment && visitEnrollmentId && (
                <AssessmentRunner
                  enrollmentId={visitEnrollmentId}
                  ident={{ scope: 'module', moduleId: neighbors.current.module.id }}
                  state={findState(assessmentStates.items, { scope: 'module', moduleId: neighbors.current.module.id }) || { ...moduleAssessment, attemptsUsed: 0, canStart: true }}
                  heading="Module assessment"
                  onFinished={afterAssessment}
                />
              )}
            </>
          ) : (
            lesson.locked ? (
              <div className="mt-8 rounded-card border border-taupe-200 bg-cream p-6" role="region" aria-label="Lesson not open yet">
                <p className="font-serif text-xl font-semibold text-charcoal">This lesson opens once you’ve finished the earlier ones.</p>
                <p className="mt-2 text-sm text-charcoal-600">{lesson.lockedReason || 'Complete the earlier lessons first.'} This course opens its lessons in order.</p>
              </div>
            ) : (
              <LockedLesson program={program} signedIn={signedIn} enrollReturn={enrollReturn} />
            )
          )}
          {previewOnly && (
            <div className="mt-10 rounded-card border border-taupe-200 bg-cream p-6">
              <p className="font-serif text-xl font-semibold text-charcoal">Enjoyed this preview?</p>
              <p className="mt-2 text-sm text-charcoal-600">
                {program.accessType === 'free' ? 'Enroll for free to unlock every lesson and save your progress.' : 'See how to get the full course on the course page.'}
              </p>
              {program.accessType === 'free' && !signedIn ? (
                <div className="mt-4 flex flex-wrap gap-3">
                  <Link to="/register" state={{ from: enrollReturn }} className="btn-primary">Enroll for free</Link>
                  <Link to="/login" state={{ from: enrollReturn }} className="btn-secondary">Sign in</Link>
                </div>
              ) : (
                <Link to={enrollReturn} className="btn-primary mt-4">{program.accessType === 'free' ? 'Enroll for free' : 'View the course'}</Link>
              )}
            </div>
          )}

          {canReadLessons && (
            <div className="mt-12 rounded-card border border-taupe-200 bg-white p-5">
              {tracking ? (
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <p className="text-sm text-charcoal-600">{isComplete ? 'You’ve completed this lesson.' : 'Finished reading? Mark it complete to track your progress.'}</p>
                  <button
                    type="button"
                    onClick={toggleComplete}
                    disabled={saving}
                    aria-pressed={isComplete}
                    className={`${isComplete ? 'btn-secondary' : 'btn-primary'} !py-2.5 disabled:opacity-60`}
                  >
                    {isComplete ? <CheckCircle2 size={16} aria-hidden="true" /> : <Circle size={16} aria-hidden="true" />}
                    {isComplete ? 'Completed — undo' : 'Mark complete'}
                  </button>
                </div>
              ) : signedIn ? (
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <p className="text-sm text-charcoal-600">Start the course to save your progress and earn any certificate.</p>
                  <button type="button" onClick={startTracking} disabled={course.busy} className="btn-primary !py-2.5 disabled:opacity-60">Start tracking</button>
                </div>
              ) : (
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <p className="text-sm text-charcoal-600">Sign in to save your progress.</p>
                  <button type="button" onClick={() => navigate('/login', { state: { from: location.pathname } })} className="btn-secondary !py-2.5">Sign in</button>
                </div>
              )}
            </div>
          )}

          <nav aria-label="Lesson navigation" className="mt-8 grid grid-cols-1 gap-3 sm:grid-cols-2">
            {neighbors.prev ? (
              <Link to={lessonUrl(neighbors.prev.lesson.id)} className="group rounded-card border border-taupe-200 bg-white p-4 hover:border-burgundy-500">
                <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-charcoal-600"><ArrowLeft size={14} aria-hidden="true" /> Previous lesson</span>
                <span className="mt-1 block font-medium text-charcoal group-hover:text-burgundy-600">{neighbors.prev.lesson.title}</span>
              </Link>
            ) : (
              <Link to={`/learning/${program.slug}`} className="group rounded-card border border-taupe-200 bg-white p-4 hover:border-burgundy-500">
                <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-charcoal-600"><ArrowLeft size={14} aria-hidden="true" /> Course overview</span>
                <span className="mt-1 block font-medium text-charcoal group-hover:text-burgundy-600">{program.title}</span>
              </Link>
            )}
            {neighbors.next ? (
              <Link to={lessonUrl(neighbors.next.lesson.id)} className="group rounded-card border border-plum-600 bg-plum-600 p-4 text-right text-ivory hover:bg-plum-700 sm:col-start-2">
                <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-ivory/80">Next lesson <ArrowRight size={14} aria-hidden="true" /></span>
                <span className="mt-1 block font-medium">{neighbors.next.lesson.title}</span>
              </Link>
            ) : (
              <Link to={`/learning/${program.slug}`} className="group rounded-card border border-plum-600 bg-plum-600 p-4 text-right text-ivory hover:bg-plum-700 sm:col-start-2">
                <span className="inline-flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-ivory/80">End of course <ArrowRight size={14} aria-hidden="true" /></span>
                <span className="mt-1 block font-medium">{program.assessment ? 'Final assessment and course summary' : 'Back to the course page'}</span>
              </Link>
            )}
          </nav>
        </article>

        <aside className="hidden lg:block" aria-label="Course progress and content">
          <div className="sticky top-24 max-h-[calc(100vh-7rem)] space-y-5 overflow-y-auto pb-4 pr-1">
            <Link to={`/learning/${program.slug}`} className="block font-serif text-lg font-semibold leading-snug text-charcoal hover:text-burgundy-600">{program.title}</Link>
            {tracking && <CourseProgress enrollment={enrollment} />}
            {tracking && <div className="mt-4"><CompletionChecklist enrollment={enrollment} compact /></div>}
            <div>
              <p className="mb-1 text-xs font-semibold uppercase tracking-[0.14em] text-charcoal-600">Course content</p>
              {curriculum()}
            </div>
          </div>
        </aside>
      </div>
    </div>
  )
}
