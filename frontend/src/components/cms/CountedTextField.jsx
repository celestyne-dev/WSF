import { useId } from 'react'
import { TEXT_LIMITS, remainingLabel } from '../../utils/textLimits'

// A caption/credit field with the server's exact limit (utils/textLimits.js):
// a live counter, the limit enforced while typing, and a clear message
// instead of a failed save. Long credits use a textarea and wrap.
export default function CountedTextField({ label, field, value, onChange, multiline = false, autoFocus = false }) {
  const id = useId()
  const max = TEXT_LIMITS[field]
  const text = value || ''
  const Tag = multiline ? 'textarea' : 'input'
  return (
    <div>
      <label htmlFor={id} className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">{label}</label>
      <Tag
        id={id}
        value={text}
        maxLength={max}
        rows={multiline ? 3 : undefined}
        autoFocus={autoFocus}
        aria-describedby={`${id}-count`}
        onChange={(e) => onChange(e.target.value)}
        className="mt-1.5 w-full border border-taupe-300 px-3 py-2 text-sm [overflow-wrap:anywhere] focus:border-burgundy-500 focus:outline-none"
      />
      <p id={`${id}-count`} aria-live="polite" className={`mt-1 text-[11px] ${text.length >= max ? 'font-semibold text-burgundy-700' : 'text-charcoal-600/70'}`}>
        {remainingLabel(text, max)}
      </p>
    </div>
  )
}
