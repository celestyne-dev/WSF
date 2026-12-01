import { CheckCircle2, Circle } from 'lucide-react'

// Learning expansion Phase 7: what completing the course needs, and what is
// still missing (decided by the server; shown so a learner knows why the
// course isn't complete yet).
export default function CompletionChecklist({ enrollment, compact = false }) {
  const items = enrollment?.completionRequirements || []
  if (!items.length || enrollment.completedAt) return null
  const missing = items.filter((i) => !i.met).length
  return (
    <section className={`rounded-card border border-taupe-200 bg-white ${compact ? 'p-4' : 'p-5'}`} aria-label="What completing this course needs">
      <p className="text-xs font-semibold uppercase tracking-[0.14em] text-charcoal-600">To complete this course</p>
      <ul className="mt-2 space-y-1.5 text-sm">
        {items.map((item) => (
          <li key={item.key} className="flex items-start gap-2">
            {item.met ? <CheckCircle2 size={16} aria-hidden="true" className="mt-0.5 shrink-0 text-emerald-700" /> : <Circle size={16} aria-hidden="true" className="mt-0.5 shrink-0 text-charcoal-600/50" />}
            <span className={item.met ? 'text-charcoal-600' : 'text-charcoal'}>
              <span className="sr-only">{item.met ? 'Done: ' : 'Still to do: '}</span>{item.label}
              {item.detail && <span className="text-xs text-charcoal-600"> · {item.detail}</span>}
            </span>
          </li>
        ))}
      </ul>
      {missing > 0 && <p className="mt-2 text-xs text-charcoal-600">{missing} step{missing === 1 ? '' : 's'} left.</p>}
    </section>
  )
}
