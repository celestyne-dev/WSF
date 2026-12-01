import { ClipboardCheck, FileText, Headphones, ListChecks, PenLine, PlayCircle } from 'lucide-react'

// Learning expansion Phase 8: what the course contains (only what is really
// there) and what completing it asks for. Public facts from the server.
const plural = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`

export default function CourseContents({ program }) {
  const c = program?.learningComponents
  const summary = program?.completionSummary
  if (!c) return null
  const items = [
    c.videos && { icon: PlayCircle, text: plural(c.videos, 'video') },
    c.audio && { icon: Headphones, text: plural(c.audio, 'audio item') },
    c.materials && { icon: FileText, text: plural(c.materials, 'downloadable material') },
    c.knowledgeChecks && { icon: ListChecks, text: plural(c.knowledgeChecks, 'knowledge check') },
    c.quizzes && { icon: ClipboardCheck, text: plural(c.quizzes, 'lesson quiz', 'lesson quizzes') },
    c.moduleAssessments && { icon: ClipboardCheck, text: plural(c.moduleAssessments, 'module assessment') },
    c.finalAssessment && { icon: ClipboardCheck, text: 'A final assessment' },
    c.assignments && { icon: PenLine, text: plural(c.assignments, 'written assignment') },
  ].filter(Boolean)
  const requirements = summary?.requirements || []
  const sequential = summary?.sequentialUnlock && summary.sequentialUnlock !== 'off'
  // Courses without media or assessments and with the original rule keep
  // their page exactly as it was.
  const onlyDefaultRule = requirements.length === 1 && requirements[0] === 'Complete every lesson'
  if (!items.length && (!requirements.length || onlyDefaultRule) && !sequential) return null
  return (
    <section className="rounded-card border border-taupe-200 bg-white p-6" aria-labelledby="course-contents-title">
      <h2 id="course-contents-title" className="font-serif text-2xl font-semibold text-charcoal">What’s in this course</h2>
      {items.length > 0 && (
        <ul className="mt-4 grid gap-2 sm:grid-cols-2">
          {items.map(({ icon: Icon, text }) => (
            <li key={text} className="flex items-center gap-2 text-charcoal"><Icon size={17} aria-hidden="true" className="shrink-0 text-plum-600" /> {text}</li>
          ))}
        </ul>
      )}
      {requirements.length > 0 && (
        <>
          <h3 className="mt-6 text-xs font-semibold uppercase tracking-[0.14em] text-charcoal-600">To complete the course</h3>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-charcoal">
            {requirements.map((r) => <li key={r}>{r}</li>)}
          </ul>
        </>
      )}
      {summary?.sequentialUnlock && summary.sequentialUnlock !== 'off' && (
        <p className="mt-3 text-sm text-charcoal-600">
          {summary.sequentialUnlock === 'modules' ? 'Modules open one at a time, after you finish the previous one.' : 'Lessons open one at a time, after you finish the previous one.'}
        </p>
      )}
      {(c.videos > 0 || c.audio > 0) && <p className="mt-3 text-xs text-charcoal-600">Watching or listening doesn’t complete a lesson: you mark each lesson complete yourself.</p>}
    </section>
  )
}
