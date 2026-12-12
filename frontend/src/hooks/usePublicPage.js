import { useEffect, useRef, useState } from 'react'
import { fetchPublicPage, mapPagePublic } from '../api/pages'
import { consumeBootstrap, readBootstrap } from '../utils/bootstrap'

// A system Page (About, Contact, Privacy, Terms, Cookies, Editorial Policy)
// by key. On a hard load the server embeds the exact GET /pages/public/<key>
// payload as a one-shot "page" bootstrap next to its visible prerender
// (spa_shell.py _set_system_page_content), so the first commit is the final
// page: no loader and no request. Otherwise (client navigation, or no
// published page) it fetches as before. undefined = loading, null = none.
export default function usePublicPage(key) {
  const [loaded, setLoaded] = useState(() => {
    const boot = readBootstrap('page', key)
    return boot?.data ? { key, page: mapPagePublic(boot.data), fromBootstrap: true } : { key: null, page: undefined }
  })
  const bootKey = useRef(loaded.fromBootstrap ? key : null)

  useEffect(() => {
    if (bootKey.current === key) {
      bootKey.current = null
      consumeBootstrap('page')
      return undefined
    }
    let active = true
    fetchPublicPage(key)
      .then((res) => active && setLoaded({ key, page: res }))
      .catch(() => active && setLoaded({ key, page: null }))
    return () => {
      active = false
    }
  }, [key])

  return loaded.key === key ? loaded.page : undefined
}
