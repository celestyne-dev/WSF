import { useEffect } from 'react'

// Sensitive pages (checkout, purchase access): links followed from here
// send no Referer at all, while the page is open.
export default function useNoReferrer() {
  useEffect(() => {
    const meta = document.createElement('meta')
    meta.name = 'referrer'
    meta.content = 'no-referrer'
    document.head.appendChild(meta)
    return () => meta.remove()
  }, [])
}
