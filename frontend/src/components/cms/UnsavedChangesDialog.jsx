import { useEffect, useRef } from 'react'

// Platform hardening (Batch A): asked before anything would replace or
// abandon unsaved editor work. Escape = keep editing (the safe default).
export default function UnsavedChangesDialog({ open, title = 'You have unsaved changes', description, saving = false, canSave = true, saveLabel = 'Save and continue', onSave, onDiscard, onCancel }) {
  const cancelRef = useRef(null)
  useEffect(() => {
    if (!open) return undefined
    cancelRef.current?.focus()
    function onKey(e) {
      if (e.key === 'Escape') onCancel?.()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [open, onCancel])
  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-charcoal-800/60 p-4">
      <div role="alertdialog" aria-modal="true" aria-labelledby="unsaved-title" aria-describedby="unsaved-desc" className="w-full max-w-md border border-taupe-200 bg-white p-6 shadow-xl">
        <h2 id="unsaved-title" className="font-serif text-xl font-semibold text-charcoal">{title}</h2>
        <p id="unsaved-desc" className="mt-2 text-sm text-charcoal-600">
          {description || 'Your changes exist only in this browser and have not been saved to WSF yet.'}
        </p>
        <div className="mt-5 flex flex-wrap justify-end gap-2">
          <button ref={cancelRef} type="button" onClick={onCancel} className="btn-secondary !px-4 !py-2 text-xs">Keep editing</button>
          <button type="button" onClick={onDiscard} className="px-4 py-2 text-xs font-semibold text-rose-600 hover:underline">Discard changes</button>
          {canSave && (
            <button type="button" onClick={onSave} disabled={saving} className="btn-primary !px-4 !py-2 text-xs disabled:opacity-60">
              {saving ? 'Saving…' : saveLabel}
            </button>
          )}
        </div>
      </div>
    </div>
  )
}
