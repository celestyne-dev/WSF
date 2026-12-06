import { useState } from 'react'
import { FileDown, FileUp } from 'lucide-react'
import ImportExportDialog from './ImportExportDialog'
import CourseImportResult from './CourseImportResult'
import { exportCourse, validateCurriculumImport } from '../../api/studioImport'
import { describeSaveError } from '../../utils/editorErrors'
import { diffNeedsConfirmation, downloadText, importedModulesToForm, readTextFile, slugForFile } from '../../utils/contentImport'

// Hardening Batch C6b/C6c: course JSON for an EXISTING course.
// Import: check -> diff (kept / added / removed, with learner progress) ->
// confirm -> the curriculum DRAFT in this editor is replaced. Saving is the
// editor's normal "Save curriculum" (version check, learner-progress guard,
// one transaction); nothing here writes. Export: the saved course, without
// learner data; answers only when asked.
export default function CurriculumJsonTools({ programId, programTitle, modules, onApply, dirty }) {
  const [open, setOpen] = useState(null)
  return (
    <div className="flex flex-wrap gap-2" data-curriculum-json-tools>
      <button type="button" onClick={() => setOpen('import')} className="inline-flex items-center gap-1.5 border border-taupe-300 bg-white px-3 py-1.5 text-xs font-semibold hover:border-burgundy-500">
        <FileUp size={13} aria-hidden="true" /> Import curriculum JSON
      </button>
      <button type="button" onClick={() => setOpen('export')} className="inline-flex items-center gap-1.5 border border-taupe-300 bg-white px-3 py-1.5 text-xs font-semibold hover:border-burgundy-500">
        <FileDown size={13} aria-hidden="true" /> Export course JSON
      </button>
      {open === 'import' && <ImportDialog programId={programId} modules={modules} onApply={(m) => { onApply(m); setOpen(null) }} onClose={() => setOpen(null)} />}
      {open === 'export' && <ExportDialog programId={programId} programTitle={programTitle} dirty={dirty} onClose={() => setOpen(null)} />}
    </div>
  )
}

function DiffView({ diff }) {
  if (!diff) return null
  return (
    <div className="border border-taupe-200 bg-white p-3 text-xs" data-curriculum-diff>
      <p className="font-semibold">Compared with the saved course</p>
      <ul className="mt-1 list-disc space-y-0.5 pl-5">
        <li>Modules: {diff.modulesUpdated} kept and updated, {diff.modulesAdded} added, {diff.modulesRemoved.length} removed</li>
        <li>Lessons: {diff.lessonsUpdated} kept and updated (same ids, learner progress kept), {diff.lessonsAdded} added, {diff.lessonsRemoved.length} removed</li>
      </ul>
      {(diff.modulesRemoved.length > 0 || diff.lessonsRemoved.length > 0) && (
        <div className="mt-2 border border-rose-300 bg-rose-50 p-2 text-rose-900" data-diff-removals>
          <p className="font-semibold">Will be removed when you save</p>
          <ul className="list-disc pl-5">
            {diff.modulesRemoved.map((m) => <li key={`m${m.id}`}>Module “{m.title}”</li>)}
            {diff.lessonsRemoved.map((l) => (
              <li key={`l${l.id}`}>Lesson “{l.title}”{l.learnersWithProgress ? ` — ${l.learnersWithProgress} learner${l.learnersWithProgress === 1 ? '' : 's'} have progress (saving will ask again)` : ''}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

function ImportDialog({ programId, modules, onApply, onClose }) {
  const [text, setText] = useState('')
  const [result, setResult] = useState(null)
  const [checkedText, setCheckedText] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [confirmed, setConfirmed] = useState(false)

  async function check(value = text) {
    setBusy(true)
    setError(null)
    setConfirmed(false)
    try {
      setResult(await validateCurriculumImport(programId, value))
      setCheckedText(value)
    } catch (err) {
      setResult(null)
      setError(describeSaveError(err, 'checking the file').message)
    } finally {
      setBusy(false)
    }
  }
  async function onFile(e) {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    try {
      const value = await readTextFile(file, 'json')
      setText(value)
      await check(value)
    } catch (err) {
      setError(err.message)
    }
  }
  const stale = result && checkedText !== text
  const needsConfirm = diffNeedsConfirmation(result?.diff)
  const canApply = result?.valid && !stale && (!needsConfirm || confirmed)
  return (
    <ImportExportDialog wide title="Import curriculum JSON into this course" onClose={onClose}
      description="Replaces the curriculum in this editor (not yet saved). Modules and lessons with this course's ids are updated in place, so learner progress stays attached. Course details, access and the final assessment are not changed.">
      <div className="space-y-4" data-curriculum-import>
        <label className="inline-flex cursor-pointer items-center gap-1.5 border border-taupe-300 bg-white px-3 py-1.5 text-xs font-semibold">
          <FileUp size={13} aria-hidden="true" /> Upload .json file
          <input type="file" accept=".json,application/json" onChange={onFile} className="sr-only" />
        </label>
        <label className="block">
          <span className="text-xs font-semibold">Course JSON</span>
          <textarea value={text} onChange={(e) => setText(e.target.value)} rows={10} spellCheck={false} className="mt-1 w-full border border-taupe-300 bg-white p-3 font-mono text-xs" />
        </label>
        <button type="button" onClick={() => check()} disabled={busy || !text.trim()} className="btn-secondary !px-4 !py-2 text-xs disabled:opacity-50">{busy ? 'Checking…' : 'Check file'}</button>
        {stale && <p className="text-xs text-amber-800">The text changed since the last check. Check it again.</p>}
        {error && <p role="alert" className="text-xs text-rose-700">{error}</p>}
        {result && <DiffView diff={result.diff} />}
        <CourseImportResult result={result} />
        {result?.valid && (
          <div className="space-y-2 border border-taupe-200 bg-white p-3">
            {needsConfirm && (
              <label className="flex items-start gap-2 text-xs text-rose-800">
                <input type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} data-confirm-curriculum-import />
                I have read what will be removed. Nothing is removed until I save the curriculum.
              </label>
            )}
            <button type="button" disabled={!canApply} data-apply-curriculum-import
              onClick={() => onApply(importedModulesToForm(result.modules, modules))}
              className="btn-primary !px-4 !py-2 text-xs disabled:opacity-50">Replace curriculum draft</button>
          </div>
        )}
      </div>
    </ImportExportDialog>
  )
}

function ExportDialog({ programId, programTitle, dirty, onClose }) {
  const [includeAnswers, setIncludeAnswers] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  async function run() {
    setBusy(true)
    setError(null)
    try {
      const doc = await exportCourse(programId, includeAnswers)
      downloadText(`${slugForFile(programTitle, 'course')}${includeAnswers ? '-with-answers' : ''}.json`, `${JSON.stringify(doc, null, 2)}\n`, 'application/json')
      onClose()
    } catch (err) {
      setError(describeSaveError(err, 'exporting the course').message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <ImportExportDialog title="Export course JSON" onClose={onClose}
      description="Course content only: no learners, progress, attempts, submissions, certificates, prices or access settings, and no file paths. Files are referenced by name.">
      <div className="space-y-3" data-course-export>
        {dirty && <p className="border border-amber-300 bg-amber-50 p-2 text-xs text-amber-900">This exports the SAVED course. Save first to include your unsaved changes.</p>}
        <label className="flex items-center gap-2 text-xs">
          <input type="checkbox" checked={includeAnswers} onChange={(e) => setIncludeAnswers(e.target.checked)} />
          Include correct answers and explanations (recorded in the audit log; keep the file within the course team)
        </label>
        <button type="button" onClick={run} disabled={busy} className="btn-primary !px-4 !py-2 text-xs disabled:opacity-50">{busy ? 'Exporting…' : 'Download JSON'}</button>
        {error && <p role="alert" className="text-xs text-rose-700">{error}</p>}
      </div>
    </ImportExportDialog>
  )
}
