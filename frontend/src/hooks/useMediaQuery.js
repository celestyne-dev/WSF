import { useSyncExternalStore } from 'react'

// True while the media query matches; false during server render and in
// environments without matchMedia. Used where something must not exist at
// all below a width (not merely be hidden with CSS), e.g. the desktop-only
// sidebar advertisement, which must never request an ad on a phone.
export default function useMediaQuery(query) {
  return useSyncExternalStore(
    (fn) => {
      if (typeof window === 'undefined' || !window.matchMedia) return () => {}
      const list = window.matchMedia(query)
      list.addEventListener('change', fn)
      return () => list.removeEventListener('change', fn)
    },
    () => (typeof window !== 'undefined' && window.matchMedia ? window.matchMedia(query).matches : false),
    () => false,
  )
}
