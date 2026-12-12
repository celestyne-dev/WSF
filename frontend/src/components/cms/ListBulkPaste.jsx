import { useId, useMemo, useState } from 'react'
import ConfirmDialog from './ConfirmDialog'
import { applyBulkList, existingItemCount, parseBulkList } from '../../utils/bulkList'

// "Bulk paste" for a List block: paste a whole list (one item per line) and
// append it to, or replace, the items. It changes only the editor's unsaved
// form, exactly like typing — nothing is saved or published here — and the
// items stay individually editable afterwards. Numbering only changes when
// the editor ticks one of the offered options.
export default function ListBulkPaste({ block, onApply, onClose }) {
  const id = useId()
  const [text, setText] = useState('')
  const [numbered, setNumbered] = useState(false)
  const [keepStart, setKeepStart] = useState(false)
  const [confirmReplace, setConfirmReplace] = useState(false)
  const parsed = useMemo(() => parseBulkList(text), [text])
  const existing = existingItemCount(block)
  const isNumbered = block.style === 'number'
  const count = parsed.items.length
  const willBeNumbered = isNumbered || numbered

  function apply(mode) {
    onApply(applyBulkList(block, parsed, { mode, numbered, keepStart: keepStart && willBeNumbered }))
    onClose()
  }

  function replace() {
    if (existing > 0) setConfirmReplace(true)
    else apply('replace')
  }

  return (
    <div className="mt-3 border border-taupe-300 bg-cream/40 p-3" role="group" aria-labelledby={`${id}-title`}>
      <p id={`${id}-title`} className="text-xs font-semibold uppercase tracking-wide text-charcoal-600">Bulk paste</p>
      <label htmlFor={`${id}-text`} className="mt-1 block text-xs text-charcoal-600">
        Paste the list, one item per line. Bullets (-, *, •, ▪, –) and numbers (1. or 1)) at the start of a line are removed; blank lines are skipped.
      </label>
      <textarea
        id={`${id}-text`}
        value={text}
        onChange={(e) => setText(e.target.value)}
        rows={8}
        className="mt-2 w-full border border-taupe-300 bg-white px-3 py-2 font-sans text-sm focus:border-burgundy-500 focus:outline-none"
        aria-describedby={`${id}-summary`}
      />
      <div id={`${id}-summary`} className="mt-2 space-y-1 text-xs text-charcoal-600" aria-live="polite">
        <p className="font-semibold">
          {count === 0 ? 'No items detected yet.' : `${count.toLocaleString('en-GB')} item${count === 1 ? '' : 's'} detected.`}
          {count > 0 && existing > 0 && ` This list already has ${existing.toLocaleString('en-GB')}.`}
        </p>
        {parsed.ordered && !parsed.sequential && (
          <p>The pasted numbers skip or repeat. The list will be numbered in order; the item text is kept as pasted.</p>
        )}
      </div>
      {parsed.ordered && (
        <div className="mt-2 space-y-1 text-xs text-charcoal-600">
          {!isNumbered && (
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={numbered} onChange={(e) => setNumbered(e.target.checked)} />
              The pasted list is numbered: make this a Numbered list
            </label>
          )}
          {parsed.start !== 1 && willBeNumbered && (
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={keepStart} onChange={(e) => setKeepStart(e.target.checked)} />
              Start this list at {parsed.start}, as pasted (otherwise its current numbering setting is kept)
            </label>
          )}
        </div>
      )}
      <div className="mt-3 flex flex-wrap gap-2">
        <button type="button" onClick={() => apply('append')} disabled={count === 0} className="btn-primary !px-3 !py-1.5 text-xs disabled:opacity-50">
          Append to list
        </button>
        <button type="button" onClick={replace} disabled={count === 0} className="btn-secondary !px-3 !py-1.5 text-xs disabled:opacity-50">
          Replace list
        </button>
        <button type="button" onClick={onClose} className="px-3 py-1.5 text-xs font-semibold text-charcoal-600 hover:text-burgundy-600">
          Cancel
        </button>
      </div>
      {confirmReplace && (
        <ConfirmDialog
          title="Replace this list?"
          description={`The ${existing.toLocaleString('en-GB')} existing item${existing === 1 ? '' : 's'} will be replaced by the ${count.toLocaleString('en-GB')} pasted. Nothing is saved until you save the page.`}
          confirmLabel="Replace list"
          onConfirm={() => {
            setConfirmReplace(false)
            apply('replace')
          }}
          onCancel={() => setConfirmReplace(false)}
        />
      )}
    </div>
  )
}
