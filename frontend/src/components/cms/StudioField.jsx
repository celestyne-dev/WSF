import { Children, cloneElement, isValidElement, useId } from 'react'

// Batch E (accessibility): the Studio editors' labelled field. A single
// input/select/textarea child is linked to the visible label (htmlFor/id,
// keeping any id the child already has); anything else (a media picker, a
// group of checkboxes) is exposed as a group named by the label.
// A first child that is a control is linked even with help text after it.
const LABELABLE = new Set(['input', 'select', 'textarea'])

export default function StudioField({ label, hint, children }) {
  const autoId = useId()
  // The first child is the control when it is an input/select/textarea;
  // anything after it (help text, a conditional error) is left as is.
  const items = Children.toArray(children)
  const only = isValidElement(items[0]) ? items[0] : null
  const labelable = !!only && typeof only.type === 'string' && LABELABLE.has(only.type)
  const controlId = labelable ? only.props.id || `studio-field-${autoId}` : undefined
  const labelId = `studio-field-label-${autoId}`
  return (
    <div role={labelable ? undefined : 'group'} aria-labelledby={labelable ? undefined : labelId}>
      <label id={labelId} htmlFor={controlId} className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">
        {label} {hint && <span className="normal-case text-charcoal-600/60">— {hint}</span>}
      </label>
      <div className="mt-1.5">{labelable && !only.props.id ? [cloneElement(only, { id: controlId }), ...items.slice(1)] : children}</div>
    </div>
  )
}
