import { useEffect } from 'react'
import { toast } from 'react-toastify'

// Platform hardening Batch B3: a field with `maxLength` silently drops
// whatever is pasted past its limit. Across Studio, a paste that would not
// fit is refused instead (nothing is inserted, the clipboard is untouched)
// and the editor is told the limit, so content is never cut off unseen.
export function pasteOverflow(field, pastedText) {
  const max = field?.maxLength
  if (!max || max < 0 || typeof field.value !== 'string') return null
  const start = field.selectionStart ?? field.value.length
  const end = field.selectionEnd ?? start
  const result = field.value.length - (end - start) + pastedText.length
  return result > max ? { max, result } : null
}

export default function useNoSilentPasteTruncation() {
  useEffect(() => {
    function onPaste(event) {
      const field = event.target
      if (!(field instanceof HTMLInputElement || field instanceof HTMLTextAreaElement)) return
      const text = event.clipboardData?.getData('text') || ''
      const over = pasteOverflow(field, text)
      if (!over) return
      event.preventDefault()
      toast.error(`Not pasted: this field takes up to ${over.max.toLocaleString()} characters and the pasted text would make it ${over.result.toLocaleString()}. Shorten the text, then paste again.`, { toastId: 'paste-limit' })
    }
    document.addEventListener('paste', onPaste, true)
    return () => document.removeEventListener('paste', onPaste, true)
  }, [])
}
