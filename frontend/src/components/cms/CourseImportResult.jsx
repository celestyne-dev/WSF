import { IssueList } from './ImportExportDialog'

// Hardening Batch C6b: what a course JSON check found, summary first.
const SUMMARY = [
  ['modules', 'Modules'], ['lessons', 'Lessons'], ['blocks', 'Blocks'], ['words', 'Words'],
  ['moduleAssessments', 'Module assessments'], ['finalAssessmentQuestions', 'Final assessment questions'],
  ['quizzes', 'Lesson quizzes'], ['knowledgeChecks', 'Knowledge checks'], ['questions', 'Questions in all'],
  ['assignments', 'Assignments'], ['videos', 'Video blocks'], ['audio', 'Audio blocks'], ['placeholders', 'File placeholders'],
]

export function CourseImportSummary({ summary }) {
  if (!summary) return null
  return (
    <dl className="grid grid-cols-2 gap-2 sm:grid-cols-4" data-course-import-summary>
      {SUMMARY.map(([key, label]) => (
        <div key={key} className={`border px-3 py-2 ${key === 'placeholders' && summary[key] ? 'border-amber-300 bg-amber-50' : 'border-taupe-200 bg-white'}`}>
          <dt className="text-[11px] uppercase tracking-wide text-charcoal-600">{label}</dt>
          <dd className="text-lg font-semibold text-charcoal" data-summary-key={key}>{(summary[key] || 0).toLocaleString()}</dd>
        </div>
      ))}
    </dl>
  )
}

export default function CourseImportResult({ result }) {
  if (!result) return null
  const { summary } = result
  return (
    <div className="space-y-3" data-course-import-result={result.valid ? 'valid' : 'invalid'}>
      <p role="status" className={`text-sm font-semibold ${result.valid ? 'text-emerald-800' : 'text-rose-800'}`}>
        {result.valid ? 'Ready: no problems found.' : `${result.errorCount} problem${result.errorCount === 1 ? '' : 's'} to fix. Nothing has been created or changed.`}
      </p>
      <CourseImportSummary summary={summary} />
      {summary?.placeholders > 0 && (
        <p className="border border-amber-300 bg-amber-50 p-3 text-xs text-amber-900">
          {summary.placeholders} file{summary.placeholders === 1 ? '' : 's'} will arrive as placeholders. Upload each file in the course's Materials and replace its placeholder; the course cannot be published until every placeholder is gone.
        </p>
      )}
      {result.errors?.length > 0 && (
        <div className="overflow-x-auto border border-rose-300 bg-rose-50" role="alert">
          <table className="w-full text-left text-xs" data-import-errors>
            <caption className="px-3 pt-2 text-left font-semibold text-rose-900">Problems{result.errorCount > result.errors.length ? ` (first ${result.errors.length} of ${result.errorCount})` : ''}</caption>
            <thead><tr className="text-rose-900"><th className="px-3 py-1.5">Where</th><th className="px-3 py-1.5">Field</th><th className="px-3 py-1.5">Problem</th></tr></thead>
            <tbody>
              {result.errors.map((e, i) => (
                <tr key={i} className="border-t border-rose-200 align-top">
                  <td className="px-3 py-1.5">{e.path}</td>
                  <td className="px-3 py-1.5 font-mono">{e.field || ''}</td>
                  <td className="px-3 py-1.5">{e.message}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <IssueList tone="amber" title="Not imported (commercial, access, publishing and identity settings are never imported)"
        items={summary?.ignoredFields} render={(f) => <span>{f.path}: <span className="font-mono">{f.field}</span></span>} />
      <IssueList tone="taupe" title="Notes" items={result.notices} render={(n) => <span>{n.path}: {n.message}</span>} />
    </div>
  )
}
