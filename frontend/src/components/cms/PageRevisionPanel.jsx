import { useState } from 'react'
import { toast } from 'react-toastify'
import { History, X } from 'lucide-react'
import { fetchPageRevision } from '../../api/pages'
import ArticleContent from '../article/ArticleContent'
import { formatDate } from '../../utils/format'
import { sameContent } from '../../utils/editorState'

// Platform hardening (Batch B): see what an earlier version of a page said,
// what differs from the saved page, and load it into the editor. Loading
// only fills the editor (as unsaved changes): nothing changes on the site
// until the editor presses Save, which validates it, writes a NEW revision
// and keeps the page's status, route and review record as they are. The
// history itself is never changed or deleted.
const FIELDS = [
  ['title', 'Title'], ['subtitle', 'Subtitle'], ['internal_name', 'Internal name'], ['content', 'Content'],
  ['seo', 'SEO'], ['effective_date', 'Effective date'], ['hero_media_id', 'Hero image'],
]

function savedValues(page) {
  return {
    title: page.title || null, subtitle: page.subtitle || null, internal_name: page.internalName || null, content: page.content || [],
    seo: page.seo || null, effective_date: page.effectiveDate || null, hero_media_id: page.heroMediaId || null,
  }
}

export default function PageRevisionPanel({ pageId, page, revisions, dirty, onLoad }) {
  const [open, setOpen] = useState(null)
  const [busy, setBusy] = useState(null)

  async function view(revision) {
    setBusy(revision.id)
    try {
      setOpen(await fetchPageRevision(pageId, revision.id))
    } catch (err) {
      toast.error(err?.response?.data?.error?.message || 'Could not open this revision.')
    } finally {
      setBusy(null)
    }
  }

  const saved = page ? savedValues(page) : null
  const changed = open && saved ? FIELDS.filter(([key]) => !sameContent(open.data[key] ?? null, saved[key] ?? null)) : []
  const missing = open?.missingMedia
  const missingCount = missing ? (missing.hero ? 1 : 0) + (missing.ogImage ? 1 : 0) + missing.blocks.length : 0

  function load() {
    if (dirty) return
    const lines = [
      `Load the version from ${formatDate(open.createdAt)} into the editor?`,
      'Nothing changes on the site until you press Save; saving keeps the page’s status and creates a new revision.',
      page?.status === 'published' ? 'This page is published: once you save, this version becomes the live text.' : null,
      missingCount ? `${missingCount} image(s) from that version no longer exist and will be left empty.` : null,
    ].filter(Boolean)
    if (!window.confirm(lines.join('\n\n'))) return
    onLoad(open)
    setOpen(null)
  }

  return (
    <>
      <ul className="divide-y divide-taupe-200">
        {revisions.map((r) => (
          <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
            <span className="flex items-center gap-2 text-charcoal-600">
              <History size={13} aria-hidden="true" /> {r.note || 'Updated'}
              {r.createdBy?.full_name && ` — ${r.createdBy.full_name}`}
              {r.blockCount != null && <span className="text-xs text-charcoal-600/70">· {r.blockCount} blocks{r.status ? ` · ${r.status}` : ''}</span>}
            </span>
            <span className="flex items-center gap-3">
              <span className="text-xs text-charcoal-600/70">{formatDate(r.createdAt)}</span>
              <button type="button" onClick={() => view(r)} disabled={busy === r.id} className="text-xs font-semibold text-burgundy-600 hover:underline">
                {busy === r.id ? 'Opening…' : 'View'}
              </button>
            </span>
          </li>
        ))}
      </ul>
      {open && (
        <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-charcoal-800/60 p-4">
          <div role="dialog" aria-modal="true" aria-labelledby="rev-title" className="my-8 w-full max-w-3xl border border-taupe-200 bg-white p-6 shadow-xl">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h2 id="rev-title" className="font-serif text-xl font-semibold text-charcoal">Revision from {formatDate(open.createdAt)}</h2>
                <p className="mt-1 text-xs text-charcoal-600">
                  {open.note || 'Updated'}{open.createdBy?.full_name ? ` · by ${open.createdBy.full_name}` : ''} · {open.blockCount ?? (open.data.content || []).length} blocks
                  {open.data.status ? ` · page was ${open.data.status}` : ''}
                </p>
              </div>
              <button type="button" onClick={() => setOpen(null)} aria-label="Close" className="p-1 text-charcoal-600 hover:text-charcoal"><X size={18} /></button>
            </div>
            <div className="mt-3 border border-taupe-200 bg-cream p-3 text-xs text-charcoal">
              {changed.length ? (
                <>Different from the saved page: <strong>{changed.map(([, label]) => label).join(', ')}</strong>
                  {changed.some(([k]) => k === 'content') && ` (${(open.data.content || []).length} blocks then, ${(page.content || []).length} now)`}.</>
              ) : 'Same as the saved page.'}
              {missingCount > 0 && <p className="mt-1 text-rose-700">{missingCount} image(s) used in this version have since been deleted.</p>}
            </div>
            <div className="mt-4 max-h-[55vh] overflow-y-auto border border-taupe-200 p-4">
              <h3 className="font-serif text-2xl font-semibold text-charcoal">{open.data.title}</h3>
              {open.data.subtitle && <p className="mt-1 text-charcoal-600">{open.data.subtitle}</p>}
              {open.data.effective_date && <p className="mt-1 text-xs text-charcoal-600">Effective date: {open.data.effective_date}</p>}
              <div className="mt-4"><ArticleContent blocks={open.data.content || []} /></div>
            </div>
            <div className="mt-4 flex flex-wrap items-center justify-end gap-2">
              {dirty && <p className="mr-auto text-xs font-semibold text-amber-700">Save or discard your unsaved changes before loading another version.</p>}
              <button type="button" onClick={() => setOpen(null)} className="btn-secondary !px-4 !py-2 text-xs">Close</button>
              <button type="button" onClick={load} disabled={dirty || changed.length === 0} className="btn-primary !px-4 !py-2 text-xs disabled:opacity-60">Load this version into the editor</button>
            </div>
          </div>
        </div>
      )}
    </>
  )
}
