// Batch D3c: the partner's own uploads — describe (alt text, caption) or
// delete an unused image. Never a Media Library: only the organization's
// records are listed, no storage paths are shown, and the server refuses
// deleting an image anything still uses (without saying where).
import { useEffect, useState } from 'react'
import { toast } from 'react-toastify'
import { Trash2 } from 'lucide-react'
import { deletePartnerMedia, fetchPartnerMedia, updatePartnerMedia } from '../../api/partnerPortal'
import { describeSaveError } from '../../utils/editorErrors'
import { inputClass } from '../../constants/learningEditor'

function MediaRow({ partnerId, item, onChanged, disabled }) {
  const [alt, setAlt] = useState(item.altText)
  const [busy, setBusy] = useState(false)
  const changed = alt !== item.altText

  async function save() {
    setBusy(true)
    try {
      await updatePartnerMedia(partnerId, item.id, { altText: alt })
      toast.success('Image description saved.')
      onChanged()
    } catch (err) {
      toast.error(describeSaveError(err, 'saving the image description').message)
    } finally {
      setBusy(false)
    }
  }

  async function remove() {
    if (!window.confirm(`Delete “${item.originalFilename}”? This can't be undone.`)) return
    setBusy(true)
    try {
      await deletePartnerMedia(partnerId, item.id)
      toast.success('Image deleted.')
      onChanged()
    } catch (err) {
      toast.error(err?.response?.data?.error?.message || 'The image could not be deleted.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <li className="flex flex-wrap items-center gap-3 border-b border-taupe-100 py-2 last:border-0">
      <img src={item.url} alt="" className="h-12 w-12 shrink-0 bg-taupe-100 object-cover" loading="lazy" />
      <div className="min-w-0 flex-1">
        <p className="truncate text-xs text-charcoal-600">{item.originalFilename}</p>
        <label className="sr-only" htmlFor={`partner-media-alt-${item.id}`}>Alt text for {item.originalFilename}</label>
        <input id={`partner-media-alt-${item.id}`} value={alt} maxLength={255} disabled={disabled || busy}
          onChange={(e) => setAlt(e.target.value)} placeholder="Describe the image for screen readers" className={inputClass} />
      </div>
      <button type="button" onClick={save} disabled={disabled || busy || !changed} className="text-sm font-semibold text-burgundy-600 disabled:opacity-40">Save</button>
      <button type="button" onClick={remove} disabled={disabled || busy} aria-label={`Delete ${item.originalFilename}`}
        className="inline-flex items-center gap-1 text-sm text-charcoal-600 hover:text-burgundy-600 disabled:opacity-40">
        <Trash2 size={14} /> Delete
      </button>
    </li>
  )
}

export default function PartnerMediaManager({ partnerId, disabled = false }) {
  const [state, setState] = useState({ items: null, error: null, tick: 0 })

  useEffect(() => {
    let active = true
    fetchPartnerMedia(partnerId, { pageSize: 200 })
      .then((res) => active && setState((s) => ({ ...s, items: res.items, error: null })))
      .catch(() => active && setState((s) => ({ ...s, items: [], error: 'Your images could not be loaded.' })))
    return () => {
      active = false
    }
  }, [partnerId, state.tick])

  const reload = () => setState((s) => ({ ...s, tick: s.tick + 1 }))

  if (state.items === null) return <p className="text-sm text-charcoal-600">Loading images…</p>
  if (state.error) return <p className="text-sm text-burgundy-600" role="alert">{state.error}</p>
  if (!state.items.length) return <p className="text-sm text-charcoal-600">No images uploaded yet. Add them from any image field.</p>
  return (
    <ul aria-label="Your organization's images">
      {state.items.map((item) => (
        <MediaRow key={`${item.id}-${item.altText}`} partnerId={partnerId} item={item} onChanged={reload} disabled={disabled} />
      ))}
    </ul>
  )
}
