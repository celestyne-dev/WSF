import { useEffect, useRef } from 'react'
import { X } from 'lucide-react'

// Hardening Batch C6: the shared shell for the import/export dialogs.
// Escape closes; focus moves to the heading on open and back to the button
// that opened it on close.
export default function ImportExportDialog({ title, description, onClose, children, wide = false }) {
  const headingRef = useRef(null)
  useEffect(() => {
    const opener = document.activeElement
    headingRef.current?.focus()
    function onKey(e) {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => {
      window.removeEventListener('keydown', onKey)
      if (opener && typeof opener.focus === 'function') opener.focus()
    }
  }, [onClose])

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-charcoal/70 p-4" role="dialog" aria-modal="true" aria-labelledby="import-export-title">
      <div className={`my-8 w-full ${wide ? 'max-w-4xl' : 'max-w-2xl'} bg-ivory p-6 shadow-card`}>
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 id="import-export-title" ref={headingRef} tabIndex={-1} className="font-serif text-xl font-semibold text-charcoal focus:outline-none">{title}</h2>
            {description && <p className="mt-1 text-sm text-charcoal-600">{description}</p>}
          </div>
          <button type="button" onClick={onClose} className="p-1 text-charcoal-600 hover:text-charcoal" aria-label="Close">
            <X size={18} aria-hidden="true" />
          </button>
        </div>
        <div className="mt-5">{children}</div>
      </div>
    </div>
  )
}

export function IssueList({ title, items, tone = 'rose', render }) {
  if (!items || !items.length) return null
  const tones = { rose: 'border-rose-300 bg-rose-50 text-rose-900', amber: 'border-amber-300 bg-amber-50 text-amber-900', taupe: 'border-taupe-200 bg-white text-charcoal' }
  return (
    <div className={`border p-3 text-xs ${tones[tone]}`} role={tone === 'rose' ? 'alert' : undefined}>
      <p className="font-semibold">{title}</p>
      <ul className="mt-1.5 max-h-60 list-disc space-y-1 overflow-y-auto pl-5">
        {items.map((item, i) => <li key={i}>{render ? render(item) : item}</li>)}
      </ul>
    </div>
  )
}
