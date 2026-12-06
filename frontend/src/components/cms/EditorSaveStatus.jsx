import { AlertTriangle, CheckCircle2, CircleDot, Loader2 } from 'lucide-react'
import { SAVE_STATES } from '../../utils/editorState'

// Platform hardening (Batch A): always says whether the work on screen is
// saved on the server or exists only in this browser.
export default function EditorSaveStatus({ state, lastSavedAt, detail }) {
  const Icon = state === 'saving' ? Loader2 : state === 'saved' ? CheckCircle2 : state === 'dirty' || state === 'recovered' ? CircleDot : AlertTriangle
  const tone = state === 'saved' ? 'text-emerald-700' : state === 'saving' ? 'text-charcoal-600' : state === 'dirty' || state === 'recovered' ? 'text-amber-700' : 'text-rose-700'
  return (
    <div role="status" aria-live="polite" className={`flex items-start gap-1.5 text-xs font-semibold ${tone}`}>
      <Icon size={14} aria-hidden="true" className={`mt-px shrink-0 ${state === 'saving' ? 'animate-spin' : ''}`} />
      <span>
        {SAVE_STATES[state]}
        {state === 'saved' && lastSavedAt && <span className="font-normal text-charcoal-600"> · last saved {new Date(lastSavedAt).toLocaleString()}</span>}
        {detail && <span className="block font-normal text-charcoal-600">{detail}</span>}
      </span>
    </div>
  )
}
