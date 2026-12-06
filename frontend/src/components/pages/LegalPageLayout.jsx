import { useEffect, useMemo, useState } from 'react'
import { ArrowUp, ChevronDown } from 'lucide-react'
import ArticleContent from '../article/ArticleContent'
import { formatDate } from '../../utils/format'
import { buildLegalToc, currentSectionId, legalDateLines } from '../../utils/legalDocument'

function TocList({ entries, activeId, onNavigate }) {
  return (
    <ol className="space-y-2.5 text-sm">
      {entries.map((h) => (
        <li key={h.id}>
          <a
            href={`#${h.id}`}
            onClick={() => onNavigate?.(h.id)}
            aria-current={activeId === h.id ? 'location' : undefined}
            className={`block border-l-2 pl-3 transition-colors hover:text-burgundy-600 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-burgundy-600 ${
              activeId === h.id ? 'border-burgundy-600 font-semibold text-charcoal' : 'border-transparent text-charcoal-600'
            } ${h.level >= 3 ? 'ml-3 text-[13px]' : ''}`}
          >
            {h.text}
          </a>
        </li>
      ))}
    </ol>
  )
}

// Long-form policy document (Privacy, Terms, Cookies, Editorial and any
// general page with an effective date). Hardening Batch C4:
// - contents list of H2/H3 (H4 keep anchors), the current section marked
//   with aria-current; a disclosure on small screens;
// - every heading has a stable, unique anchor, and a deep link
//   (/privacy#cookies) scrolls to it once the content has loaded;
// - "Effective date" and "Last reviewed" are shown separately, only when set;
// - a readable 760px measure, "Back to top" link, and print styling
//   (data-legal-document; see index.css) that hides navigation.
// No policy wording lives here: everything comes from the CMS page.
export default function LegalPageLayout({ effectiveDate, lastReviewedOn, content = [] }) {
  const [mobileNavOpen, setMobileNavOpen] = useState(false)
  const { idByIndex, entries } = useMemo(() => buildLegalToc(content), [content])
  const [activeId, setActiveId] = useState(null)
  const dates = legalDateLines({ effectiveDate, lastReviewedOn })
  const hasToc = entries.length > 0

  // Deep links: the content arrives after the browser has already tried to
  // scroll to the #fragment, so do it once the headings exist.
  useEffect(() => {
    const hash = decodeURIComponent(window.location.hash.slice(1))
    if (!hash) return
    const target = document.getElementById(hash)
    if (target) target.scrollIntoView({ block: 'start' })
  }, [content])

  useEffect(() => {
    if (!hasToc) return undefined
    let frame = null
    const update = () => {
      frame = null
      const positions = entries
        .map((h) => ({ id: h.id, el: document.getElementById(h.id) }))
        .filter((h) => h.el)
        .map((h) => ({ id: h.id, top: h.el.getBoundingClientRect().top }))
      setActiveId(currentSectionId(positions))
    }
    const onScroll = () => {
      if (frame === null) frame = window.requestAnimationFrame(update)
    }
    onScroll()
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => {
      window.removeEventListener('scroll', onScroll)
      if (frame !== null) window.cancelAnimationFrame(frame)
    }
  }, [entries, hasToc])

  return (
    <div data-legal-document className={hasToc ? 'lg:grid lg:grid-cols-[260px_minmax(0,1fr)] lg:gap-14' : ''}>
      {hasToc && (
        <>
          <div className="mb-8 border border-taupe-200 lg:hidden" data-print-hide>
            <button
              type="button"
              onClick={() => setMobileNavOpen((v) => !v)}
              aria-expanded={mobileNavOpen}
              aria-controls="legal-toc-mobile"
              className="flex w-full items-center justify-between px-4 py-3 text-left text-sm font-semibold text-charcoal"
            >
              On this page <span className="sr-only">({entries.length} sections)</span>
              <ChevronDown size={18} className={`text-charcoal-600 transition-transform ${mobileNavOpen ? 'rotate-180' : ''}`} aria-hidden="true" />
            </button>
            {mobileNavOpen && (
              <nav id="legal-toc-mobile" aria-label="On this page" className="max-h-[60vh] overflow-y-auto border-t border-taupe-200 px-4 py-4">
                <TocList entries={entries} activeId={activeId} onNavigate={(id) => { setActiveId(id); setMobileNavOpen(false) }} />
              </nav>
            )}
          </div>

          <aside className="hidden lg:block" data-print-hide>
            <nav aria-label="On this page" className="sticky top-28 max-h-[calc(100vh-8rem)] overflow-y-auto pr-2">
              <p className="eyebrow mb-4">On this page</p>
              <TocList entries={entries} activeId={activeId} onNavigate={setActiveId} />
            </nav>
          </aside>
        </>
      )}

      <div className="max-w-[760px] min-w-0">
        {dates.length > 0 && (
          <dl className="mb-8 flex flex-wrap gap-x-8 gap-y-1 border-b border-taupe-200 pb-6 text-sm text-charcoal-600" data-legal-dates>
            {dates.map((d) => (
              <div key={d.key} className="flex gap-1.5">
                <dt>{d.label}:</dt>
                <dd className="font-medium text-charcoal">{formatDate(d.value)}</dd>
              </div>
            ))}
          </dl>
        )}
        <ArticleContent blocks={content} headingIdForBlock={(block, i) => idByIndex.get(i)} />
        {hasToc && (
          <p className="mt-12 border-t border-taupe-200 pt-6" data-print-hide>
            <a href="#document-top" onClick={(e) => { const top = document.getElementById('document-top'); if (!top) return; e.preventDefault(); window.scrollTo({ top: 0 }); top.focus() }} className="inline-flex items-center gap-1.5 text-sm font-semibold text-burgundy-600 hover:underline">
              <ArrowUp size={14} aria-hidden="true" /> Back to top
            </a>
          </p>
        )}
      </div>
    </div>
  )
}
