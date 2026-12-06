import { useId, useState } from 'react'
import { cleanLines, listFieldProblem } from '../../utils/lineList'

// Platform hardening (Batch A): a "one item per line" list with its real
// server limits shown before saving: how many items (e.g. 8/12) and how long
// each may be. Empty lines are ignored for the count and on save; nothing
// is cut off silently: going over a limit is shown here and blocks saving
// (see listFieldProblem) while every typed line stays in the box.
export default function LineListField({ label, hint, value, onChange, maxItems, maxLength, rows = 3, error }) {
  const id = useId()
  // The box keeps exactly what was typed (blank lines included) so pressing
  // Enter starts a new line; the parent receives the raw lines.
  const [text, setText] = useState(() => (value || []).join('\n'))
  const [lastValue, setLastValue] = useState(value)
  if (value !== lastValue) {
    setLastValue(value)
    if (cleanLines(value).join('\n') !== cleanLines(text.split('\n')).join('\n')) setText((value || []).join('\n'))
  }
  const items = cleanLines(text.split('\n'))
  const problem = error || listFieldProblem(text.split('\n'), { maxItems, maxLength, label })
  return (
    <div>
      <div className="flex items-baseline justify-between gap-2">
        <label htmlFor={id} className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">
          {label} {hint && <span className="normal-case text-charcoal-600/60">— {hint}</span>}
        </label>
        {maxItems && (
          <span className={`text-[11px] ${items.length > maxItems ? 'font-semibold text-rose-600' : 'text-charcoal-600/70'}`} aria-live="polite">
            {items.length}/{maxItems}
          </span>
        )}
      </div>
      <textarea
        id={id}
        rows={rows}
        value={text}
        onChange={(e) => {
          setText(e.target.value)
          onChange(e.target.value.split('\n'))
        }}
        aria-invalid={!!problem}
        aria-describedby={`${id}-help`}
        className={`mt-1.5 w-full border px-3 py-2.5 text-sm focus:outline-none ${problem ? 'border-rose-500' : 'border-taupe-300 focus:border-burgundy-500'}`}
      />
      <p id={`${id}-help`} className={`mt-1 text-[11px] ${problem ? 'text-rose-600' : 'text-charcoal-600/70'}`}>
        {problem || [maxItems && `Up to ${maxItems}`, maxLength && `${maxLength} characters each`].filter(Boolean).join(', ') || 'One per line.'}
      </p>
    </div>
  )
}
