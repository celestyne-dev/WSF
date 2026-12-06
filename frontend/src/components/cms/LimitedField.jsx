import { useId } from 'react'

// Platform hardening Batch B3: a text input / textarea with its server limit
// shown instead of enforced by `maxLength` (which silently drops whatever is
// pasted past the limit). Everything typed or pasted stays in the box; past
// the limit the counter turns red and the editor's pre-save check (and the
// server) refuse the save with a message naming the field.
function Counter({ id, length, limit }) {
  if (!limit || length < limit * 0.8) return null
  const over = length > limit
  return (
    <span id={id} aria-live="polite" className={`mt-0.5 block text-right text-[11px] ${over ? 'font-semibold text-rose-600' : 'text-charcoal-600/70'}`}>
      {length.toLocaleString()}/{limit.toLocaleString()}{over ? ` — ${(length - limit).toLocaleString()} over the limit` : ''}
    </span>
  )
}

function useLimit(value, limit) {
  const id = useId()
  const length = typeof value === 'string' ? value.length : 0
  return { id, length, over: !!limit && length > limit }
}

export function LimitedInput({ limit, className = '', wrapperClassName = '', ...props }) {
  const { id, length, over } = useLimit(props.value, limit)
  return (
    <div className={`min-w-0 flex-1 ${wrapperClassName}`}>
      <input {...props} aria-invalid={over || undefined} aria-describedby={over || length >= limit * 0.8 ? id : undefined}
        className={`${className} ${over ? '!border-rose-500' : ''}`} />
      <Counter id={id} length={length} limit={limit} />
    </div>
  )
}

export function LimitedTextarea({ limit, className = '', wrapperClassName = '', ...props }) {
  const { id, length, over } = useLimit(props.value, limit)
  return (
    <div className={`min-w-0 flex-1 ${wrapperClassName}`}>
      <textarea {...props} aria-invalid={over || undefined} aria-describedby={over || length >= limit * 0.8 ? id : undefined}
        className={`${className} ${over ? '!border-rose-500' : ''}`} />
      <Counter id={id} length={length} limit={limit} />
    </div>
  )
}
