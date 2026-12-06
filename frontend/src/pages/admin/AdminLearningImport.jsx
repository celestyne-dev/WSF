import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { FileUp } from 'lucide-react'
import AdminPageHeader from '../../components/cms/AdminPageHeader'
import CourseImportResult from '../../components/cms/CourseImportResult'
import { createCourseFromImport, validateCourseImport } from '../../api/studioImport'
import { describeSaveError } from '../../utils/editorErrors'
import { readTextFile } from '../../utils/contentImport'
import { COURSE_TEMPLATES, templateDocument } from '../../utils/courseTemplates'
import { toast } from 'react-toastify'

// Hardening Batch C6b: a new DRAFT course from wsf-program JSON.
// Paste or upload -> check (summary first, every problem with its place) ->
// fix -> create the draft. Publishing, prices, access and instructors are set
// in the course editor afterwards; an import never sets them.
export default function AdminLearningImport() {
  const navigate = useNavigate()
  const [text, setText] = useState('')
  const [result, setResult] = useState(null)
  const [checkedText, setCheckedText] = useState(null)
  const [busy, setBusy] = useState(null)
  const [error, setError] = useState(null)
  const [template, setTemplate] = useState('')

  async function check(value = text) {
    setBusy('check')
    setError(null)
    try {
      setResult(await validateCourseImport(value))
      setCheckedText(value)
    } catch (err) {
      setResult(null)
      setError(describeSaveError(err, 'checking the file').message)
    } finally {
      setBusy(null)
    }
  }

  async function create() {
    setBusy('create')
    setError(null)
    try {
      const created = await createCourseFromImport(checkedText)
      toast.success('Draft course created. Review it, then set access, instructors and publishing in the editor.')
      navigate(`/admin/learning/${created.program.id}`)
    } catch (err) {
      const details = err?.response?.data?.error?.details
      if (details?.errors) setResult(details)
      setError(describeSaveError(err, 'creating the course').message)
    } finally {
      setBusy(null)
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

  function applyTemplate() {
    if (!template) return
    if (text.trim() && !window.confirm('Replace the text in the box with this empty structure?')) return
    setText(`${JSON.stringify(templateDocument(template), null, 2)}\n`)
    setResult(null)
  }

  const stale = result && checkedText !== text
  return (
    <div className="max-w-5xl">
      <AdminPageHeader
        title="Import a course"
        description="Create a new draft course from a wsf-program JSON file (see STUDIO_CONTENT_IMPORT_GUIDE.md for the format, samples and a prompt for drafting one)."
        actions={<Link to="/admin/learning" className="btn-secondary !px-4 !py-2 text-xs">Back to Learning</Link>}
      />
      <div className="space-y-4 border border-taupe-200 bg-white p-6" data-course-import>
        <div className="flex flex-wrap items-center gap-3">
          <label className="inline-flex cursor-pointer items-center gap-1.5 border border-taupe-300 bg-white px-3 py-1.5 text-xs font-semibold">
            <FileUp size={13} aria-hidden="true" /> Upload .json file
            <input type="file" accept=".json,application/json" onChange={onFile} className="sr-only" />
          </label>
          <span className="text-xs text-charcoal-600">Up to 2 MB, 60 modules, 400 lessons. Nothing is created until you press “Create draft course”.</span>
        </div>
        <div className="flex flex-wrap items-end gap-2 border border-taupe-200 bg-taupe-50 p-3" data-course-templates>
          <label className="text-xs">
            <span className="block font-semibold text-charcoal">Or start from an empty structure</span>
            <select value={template} onChange={(e) => setTemplate(e.target.value)} className="mt-1 border border-taupe-300 bg-white px-2 py-1.5 text-xs">
              <option value="">Choose a template…</option>
              {COURSE_TEMPLATES.map((t) => <option key={t.key} value={t.key}>{t.label}</option>)}
            </select>
          </label>
          <button type="button" onClick={applyTemplate} disabled={!template} className="btn-secondary !px-3 !py-1.5 text-xs disabled:opacity-50">Use template</button>
          <p className="w-full text-[11px] text-charcoal-600">
            {template ? COURSE_TEMPLATES.find((t) => t.key === template)?.hint : 'Titles in [brackets] are placeholders; add or remove modules and lessons freely before checking. No lesson content is generated.'}
          </p>
        </div>
        <label className="block">
          <span className="text-xs font-semibold text-charcoal">Course JSON</span>
          <textarea value={text} onChange={(e) => setText(e.target.value)} rows={14} spellCheck={false}
            className="mt-1 w-full border border-taupe-300 p-3 font-mono text-xs" placeholder='{"format": "wsf-program", "version": 1, "program": {"title": "…"}, "modules": []}' />
        </label>
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={() => check()} disabled={!!busy || !text.trim()} className="btn-secondary !px-4 !py-2 text-xs disabled:opacity-50">
            {busy === 'check' ? 'Checking…' : 'Check file'}
          </button>
          <button type="button" onClick={create} disabled={!!busy || !result?.valid || stale} className="btn-primary !px-4 !py-2 text-xs disabled:opacity-50" data-create-course>
            {busy === 'create' ? 'Creating…' : 'Create draft course'}
          </button>
        </div>
        {stale && <p className="text-xs text-amber-800">The text changed since the last check. Check it again before creating the course.</p>}
        {error && <p role="alert" className="text-xs text-rose-700">{error}</p>}
        <CourseImportResult result={result} />
      </div>
    </div>
  )
}
