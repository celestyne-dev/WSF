import { useState } from 'react'
import { toast } from 'react-toastify'
import { History, X } from 'lucide-react'
import { fetchArticleRevision } from '../../api/articles'
import ArticleContent from '../article/ArticleContent'
import { formatDate } from '../../utils/format'
import { sameContent } from '../../utils/editorState'
import { ARTICLE_RESTORABLE_FIELDS, restorableArticleValues } from '../../utils/articleRevisions'

// Platform hardening Batch B4: the article equivalent of PageRevisionPanel.
// View an earlier version, see what differs from the saved article, and load
// its writing into the editor. Loading only fills the editor (as unsaved
// changes): nothing changes on the site until Save, which validates it,
// writes a NEW revision and keeps the article's status, slug and workflow.
// The history itself is never changed or deleted.
export default function ArticleRevisionPanel({ slug, savedForm, toForm, revisions, dirty, onLoad }) {
  const [open, setOpen] = useState(null)
  const [busy, setBusy] = useState(null)

  async function view(revision) {
    setBusy(revision.id)
    try {
      const rev = await fetchArticleRevision(slug, revision.id)
      setOpen({ ...rev, form: toForm(rev.article) })
    } catch (err) {
      toast.error(err?.response?.data?.error?.message || 'Could not open this revision.')
    } finally {
      setBusy(null)
    }
  }

  const then = open ? restorableArticleValues(open.form) : null
  const now = savedForm ? restorableArticleValues(savedForm) : null
  const changed = then && now ? ARTICLE_RESTORABLE_FIELDS.filter(([key]) => !sameContent(then[key], now[key])) : []
  const missing = open?.missingMedia
  const missingCount = missing ? (missing.hero ? 1 : 0) + (missing.ogImage ? 1 : 0) + missing.blocks.length : 0

  function load() {
    if (dirty) return
    const lines = [
      `Load the version from ${formatDate(open.createdAt)} into the editor?`,
      'Only the writing is loaded (title, subtitle, excerpt, body, sources, images and SEO). Nothing changes on the site until you press Save; saving keeps the article’s status, address and workflow and creates a new revision.',
      savedForm?.status === 'published' ? 'This article is published: once you save, this version becomes the live text.' : null,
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
          <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-xs">
            <span className="flex items-center gap-1.5 text-charcoal-600">
              <History size={12} aria-hidden="true" /> {r.note || 'Updated'}
              {r.createdBy && ` — ${r.createdBy}`}
              {r.blockCount != null && <span className="text-charcoal-600/70">· {r.blockCount} blocks{r.status ? ` · ${r.status.replace(/_/g, ' ')}` : ''}</span>}
            </span>
            <span className="flex items-center gap-2">
              <span className="text-charcoal-600/70">{formatDate(r.createdAt)}</span>
              <button type="button" onClick={() => view(r)} disabled={busy === r.id} className="font-semibold text-burgundy-600 hover:underline">
                {busy === r.id ? 'Opening…' : 'View'}
              </button>
            </span>
          </li>
        ))}
      </ul>
      {open && (
        <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-charcoal-800/60 p-4">
          <div role="dialog" aria-modal="true" aria-labelledby="article-rev-title" className="my-8 w-full max-w-3xl border border-taupe-200 bg-white p-6 shadow-xl">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h2 id="article-rev-title" className="font-serif text-xl font-semibold text-charcoal">Revision from {formatDate(open.createdAt)}</h2>
                <p className="mt-1 text-xs text-charcoal-600">
                  {open.note || 'Updated'}{open.createdBy ? ` · by ${open.createdBy}` : ''} · {(open.form.content || []).length} blocks
                  {open.status ? ` · article was ${open.status.replace(/_/g, ' ')}` : ''}
                </p>
              </div>
              <button type="button" onClick={() => setOpen(null)} aria-label="Close" className="p-1 text-charcoal-600 hover:text-charcoal"><X size={18} /></button>
            </div>
            <div className="mt-3 border border-taupe-200 bg-cream p-3 text-xs text-charcoal">
              {changed.length ? (
                <>Different from the saved article: <strong>{changed.map(([, label]) => label).join(', ')}</strong>
                  {changed.some(([k]) => k === 'content') && ` (${(open.form.content || []).length} blocks then, ${(savedForm.content || []).length} now)`}.</>
              ) : 'Same writing as the saved article.'}
              {missingCount > 0 && <p className="mt-1 text-rose-700">{missingCount} image(s) used in this version have since been deleted.</p>}
            </div>
            <div className="mt-4 max-h-[55vh] overflow-y-auto border border-taupe-200 p-4">
              <h3 className="font-serif text-2xl font-semibold text-charcoal">{open.form.title}</h3>
              {open.form.subtitle && <p className="mt-1 text-charcoal-600">{open.form.subtitle}</p>}
              {open.form.excerpt && <p className="mt-2 text-sm italic text-charcoal-600">{open.form.excerpt}</p>}
              <div className="mt-4"><ArticleContent blocks={open.form.content || []} /></div>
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
