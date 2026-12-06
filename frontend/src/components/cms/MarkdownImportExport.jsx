import { useState } from 'react'
import { FileDown, FileUp } from 'lucide-react'
import ImportExportDialog, { IssueList } from './ImportExportDialog'
import { exportMarkdown, importMarkdown } from '../../api/studioImport'
import { applyImportedBlocks, blockPreview, canApplyImport, downloadText, readTextFile, slugForFile } from '../../utils/contentImport'
import { describeSaveError } from '../../utils/editorErrors'

const TARGET_NAMES = { page: 'page', article: 'article', lesson: 'lesson' }

// Hardening Batch C6a/C6c: Markdown into and out of a block editor.
// Paste or upload -> check -> preview -> fix -> apply to the UNSAVED draft
// (append, or replace after confirming). The editor's own Save and Publish
// stay separate steps; nothing here writes to the server.
export default function MarkdownImportExport({ target, blocks, onApply, title = '' }) {
  const [open, setOpen] = useState(null) // 'import' | 'export' | null
  return (
    <div className="flex flex-wrap gap-2" data-markdown-tools={target}>
      <button type="button" onClick={() => setOpen('import')} className="inline-flex items-center gap-1.5 border border-taupe-300 bg-white px-3 py-1.5 text-xs font-semibold text-charcoal hover:border-burgundy-500">
        <FileUp size={13} aria-hidden="true" /> Import Markdown
      </button>
      <button type="button" onClick={() => setOpen('export')} className="inline-flex items-center gap-1.5 border border-taupe-300 bg-white px-3 py-1.5 text-xs font-semibold text-charcoal hover:border-burgundy-500">
        <FileDown size={13} aria-hidden="true" /> Export Markdown
      </button>
      {open === 'import' && (
        <ImportDialog target={target} currentCount={(blocks || []).length} onClose={() => setOpen(null)}
          onApply={(imported, mode, confirmed) => { onApply(applyImportedBlocks(blocks, imported, mode, confirmed)); setOpen(null) }} />
      )}
      {open === 'export' && <ExportDialog target={target} blocks={blocks} title={title} onClose={() => setOpen(null)} />}
    </div>
  )
}

function ImportDialog({ target, currentCount, onClose, onApply }) {
  const [text, setText] = useState('')
  const [result, setResult] = useState(null)
  const [checking, setChecking] = useState(false)
  const [error, setError] = useState(null)
  const [mode, setMode] = useState('append')
  const [confirmed, setConfirmed] = useState(false)
  const [applied, setApplied] = useState(false)

  async function check(value = text) {
    setChecking(true)
    setError(null)
    try {
      setResult(await importMarkdown(value, target))
    } catch (err) {
      setResult(null)
      setError(describeSaveError(err, 'checking the Markdown').message)
    } finally {
      setChecking(false)
    }
  }

  async function onFile(e) {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    try {
      const value = await readTextFile(file, 'markdown')
      setText(value)
      setResult(null)
      await check(value)
    } catch (err) {
      setError(err.message)
    }
  }

  const ready = canApplyImport(result)
  const needsConfirm = mode === 'replace' && currentCount > 0
  return (
    <ImportExportDialog title={`Import Markdown into this ${TARGET_NAMES[target]}`} onClose={onClose} wide
      description="Paste or upload Markdown, check it, then add it to the draft. Nothing is saved until you save the editor; publishing stays a separate step.">
      <div className="space-y-4" data-markdown-import>
        <div className="flex flex-wrap items-center gap-3">
          <label className="inline-flex cursor-pointer items-center gap-1.5 border border-taupe-300 bg-white px-3 py-1.5 text-xs font-semibold">
            <FileUp size={13} aria-hidden="true" /> Upload .md file
            <input type="file" accept=".md,.markdown,.txt,text/markdown,text/plain" onChange={onFile} className="sr-only" />
          </label>
          <span className="text-xs text-charcoal-600">Up to 200 KB. See STUDIO_CONTENT_IMPORT_GUIDE.md for what converts.</span>
        </div>
        <label className="block">
          <span className="text-xs font-semibold text-charcoal">Markdown</span>
          <textarea value={text} onChange={(e) => { setText(e.target.value); setResult(null); setApplied(false) }} rows={12}
            className="mt-1 w-full border border-taupe-300 bg-white p-3 font-mono text-xs" placeholder={'## Heading\n\nA paragraph with **bold** and a [link](https://example.org).'} />
        </label>
        <button type="button" onClick={() => check()} disabled={checking || !text.trim()} className="btn-primary !px-4 !py-2 text-xs disabled:opacity-50">
          {checking ? 'Checking…' : result ? 'Check again' : 'Check Markdown'}
        </button>
        {error && <p role="alert" className="text-xs text-rose-700">{error}</p>}

        {result && (
          <div className="space-y-3" data-import-result={result.ok ? 'ok' : 'problems'}>
            <p className="text-sm text-charcoal" role="status" data-import-stats>
              {result.stats.blocks} block{result.stats.blocks === 1 ? '' : 's'} · {result.stats.words.toLocaleString()} word{result.stats.words === 1 ? '' : 's'}
              {result.stats.byType.length > 0 && ` · ${result.stats.byType.map((t) => `${t.count} ${t.label}`).join(', ')}`}
            </p>
            {result.title && <p className="text-xs text-charcoal-600">Title found: “{result.title}”. It is not applied; set the title field yourself.</p>}
            <IssueList title="Fix these before importing" items={result.errors} />
            <IssueList title="Over Studio limits (saving would be refused). Edit the Markdown and check again." items={result.problems} />
            <IssueList tone="amber" title="Not supported: what happened to each item" items={result.unsupported}
              render={(u) => <span data-unsupported-line={u.line}>Line {u.line}: {u.element} <strong>{u.action}</strong>{u.detail ? ` (${u.detail})` : ''}</span>} />
            <IssueList tone="taupe" title="Notes" items={result.notices} />
            {result.blocks.length > 0 && (
              <details className="border border-taupe-200 bg-white" open={result.blocks.length <= 12}>
                <summary className="cursor-pointer px-3 py-2 text-xs font-semibold">Preview ({result.blocks.length} blocks)</summary>
                <ol className="max-h-64 overflow-y-auto border-t border-taupe-200 px-3 py-2 text-xs" data-import-preview>
                  {result.blocks.map((b, i) => (
                    <li key={i} className="flex gap-2 py-0.5"><span className="w-28 shrink-0 font-semibold text-charcoal-600">{i + 1}. {b.type === 'heading' ? `H${b.level}` : b.type}</span><span className="truncate">{blockPreview(b)}</span></li>
                  ))}
                </ol>
              </details>
            )}
            {ready && (
              <fieldset className="space-y-2 border border-taupe-200 bg-white p-3">
                <legend className="px-1 text-xs font-semibold">Add to the draft</legend>
                <label className="flex items-center gap-2 text-xs"><input type="radio" name="md-mode" checked={mode === 'append'} onChange={() => setMode('append')} /> Add after the current content ({currentCount} block{currentCount === 1 ? '' : 's'} kept)</label>
                <label className="flex items-center gap-2 text-xs"><input type="radio" name="md-mode" checked={mode === 'replace'} onChange={() => { setMode('replace'); setConfirmed(false) }} /> Replace the current content</label>
                {needsConfirm && (
                  <label className="ml-5 flex items-center gap-2 text-xs text-rose-800">
                    <input type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} data-confirm-replace />
                    I understand this removes the {currentCount} block{currentCount === 1 ? '' : 's'} now in the editor from the draft (the saved version is unchanged until I save).
                  </label>
                )}
                <button type="button" disabled={needsConfirm && !confirmed} data-apply-import
                  onClick={() => { setApplied(true); onApply(result.blocks, mode, mode === 'replace' ? (needsConfirm ? confirmed : true) : false) }}
                  className="btn-primary !px-4 !py-2 text-xs disabled:opacity-50">
                  {mode === 'replace' ? 'Replace draft content' : 'Add to draft'}
                </button>
                {applied && <span className="sr-only" role="status">Added to the draft.</span>}
              </fieldset>
            )}
          </div>
        )}
      </div>
    </ImportExportDialog>
  )
}

function ExportDialog({ target, blocks, title, onClose }) {
  const [includeAnswers, setIncludeAnswers] = useState(false)
  const [result, setResult] = useState(null)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const hasAnswers = target === 'lesson' && (blocks || []).some((b) => b?.type === 'quiz' || b?.type === 'knowledgeCheck')

  async function run() {
    setBusy(true)
    setError(null)
    try {
      setResult(await exportMarkdown(blocks || [], target, includeAnswers))
    } catch (err) {
      setError(describeSaveError(err, 'exporting').message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <ImportExportDialog title="Export Markdown" onClose={onClose}
      description="Exports the content currently in the editor, including unsaved changes. Re-importing the file gives the same blocks.">
      <div className="space-y-3" data-markdown-export>
        {hasAnswers && (
          <label className="flex items-center gap-2 text-xs">
            <input type="checkbox" checked={includeAnswers} onChange={(e) => { setIncludeAnswers(e.target.checked); setResult(null) }} />
            Include correct answers and explanations (keep the file within the course team)
          </label>
        )}
        <button type="button" onClick={run} disabled={busy} className="btn-primary !px-4 !py-2 text-xs disabled:opacity-50">{busy ? 'Exporting…' : 'Create Markdown'}</button>
        {error && <p role="alert" className="text-xs text-rose-700">{error}</p>}
        {result && (
          <>
            <IssueList tone="amber" title="Notes" items={result.notes} />
            <textarea readOnly value={result.markdown} rows={12} aria-label="Exported Markdown" className="w-full border border-taupe-300 bg-white p-3 font-mono text-xs" data-export-output />
            <div className="flex gap-2">
              <button type="button" className="btn-secondary !px-4 !py-2 text-xs" onClick={() => downloadText(`${slugForFile(title, target)}.md`, result.markdown)}>Download .md</button>
              <button type="button" className="btn-secondary !px-4 !py-2 text-xs" onClick={() => navigator.clipboard?.writeText(result.markdown)}>Copy</button>
            </div>
          </>
        )}
      </div>
    </ImportExportDialog>
  )
}
