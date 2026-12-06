import { AlertTriangle } from 'lucide-react'

// Platform hardening Batch B3: the full list of content-limit problems that
// stopped a save, each naming the block and field.
export default function LimitProblemList({ problems, title = 'Not saved: some content is over a limit' }) {
  if (!problems?.length) return null
  return (
    <div role="alert" className="my-3 border border-rose-300 bg-rose-50 p-3 text-xs text-rose-800">
      <p className="flex items-center gap-1.5 font-semibold"><AlertTriangle size={14} aria-hidden="true" /> {title}</p>
      <ul className="mt-1.5 list-disc space-y-0.5 pl-5">
        {problems.slice(0, 30).map((p) => <li key={p}>{p}</li>)}
      </ul>
      {problems.length > 30 && <p className="mt-1">…and {problems.length - 30} more.</p>}
    </div>
  )
}
