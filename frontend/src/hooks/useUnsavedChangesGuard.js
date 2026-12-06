import { useEffect, useRef } from 'react'

// Platform hardening (Batch A): protects an editor's unsaved work.
//   * refresh, closing the tab, typing another address -> the browser's own
//     "Leave site?" prompt (beforeunload; browsers don't allow custom text);
//   * clicking any in-app link (Studio sidebar, "Back to all pages", another
//     record) -> the click is held and onRequestLeave(path) is called so the
//     editor can offer Save and continue / Discard / Keep editing.
// WSF uses <BrowserRouter>, which has no navigation-blocking API, so links
// are intercepted at the document (capture phase, before React Router's own
// click handler). The browser Back button can't be held this way: the
// editor keeps a per-tab safety copy of the draft (utils/editorDrafts.js)
// that it offers back when the page is reopened.
export default function useUnsavedChangesGuard(dirty, onRequestLeave) {
  const dirtyRef = useRef(dirty)
  const leaveRef = useRef(onRequestLeave)
  useEffect(() => {
    dirtyRef.current = dirty
    leaveRef.current = onRequestLeave
  })

  useEffect(() => {
    function onBeforeUnload(event) {
      if (!dirtyRef.current) return undefined
      event.preventDefault()
      event.returnValue = ''
      return ''
    }
    function onClick(event) {
      if (!dirtyRef.current || event.defaultPrevented || event.button !== 0) return
      if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
      const anchor = event.target?.closest?.('a[href]')
      if (!anchor || anchor.target === '_blank' || anchor.hasAttribute('download')) return
      let url
      try {
        url = new URL(anchor.href, window.location.href)
      } catch {
        return
      }
      if (url.origin !== window.location.origin) return
      const next = `${url.pathname}${url.search}${url.hash}`
      if (url.pathname === window.location.pathname && url.search === window.location.search) return
      event.preventDefault()
      event.stopPropagation()
      leaveRef.current?.(next)
    }
    window.addEventListener('beforeunload', onBeforeUnload)
    document.addEventListener('click', onClick, true)
    return () => {
      window.removeEventListener('beforeunload', onBeforeUnload)
      document.removeEventListener('click', onClick, true)
    }
  }, [])
}
