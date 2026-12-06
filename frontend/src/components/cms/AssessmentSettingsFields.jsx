// Learning expansion Phase 6: the rules of a graded assessment (lesson
// quiz, module assessment or final assessment). Defaults: pass mark 70%,
// unlimited attempts, best score counts, no shuffling, no time limit,
// right/wrong feedback. The server re-validates everything on save.
import RichTextField from './RichTextField'
import { LimitedInput } from './LimitedField'
import { DEFAULT_ASSESSMENT_SETTINGS } from '../../utils/assessments'

const input = 'w-full border border-taupe-300 px-3 py-2 text-sm focus:border-burgundy-500 focus:outline-none'


export default function AssessmentSettingsFields({ value, onChange, showTitle = true, showRequired = true, showPassingScore = true, idPrefix = 'assessment' }) {
  const v = { ...DEFAULT_ASSESSMENT_SETTINGS, ...(value || {}) }
  const set = (key, next) => onChange({ ...v, [key]: next })
  const num = (raw) => (raw === '' ? null : Number(raw))
  return (
    <div className="space-y-3">
      {showTitle && (
        <div className="grid gap-2">
          <LimitedInput value={v.title || ''} onChange={(e) => set('title', e.target.value)} limit={160} placeholder="Title (optional)" aria-label="Assessment title" className={input} />
          <RichTextField value={v.instructions || ''} onChange={(html) => set('instructions', html)} placeholder="Instructions shown before starting (optional)" />
        </div>
      )}
      <div className="grid gap-3 sm:grid-cols-3">
        {showPassingScore && (
          <label className="text-xs text-charcoal-600">Pass mark (%)
            <input type="number" min={1} max={100} value={v.passingScore ?? 70} onChange={(e) => set('passingScore', num(e.target.value) || 70)} className={input} />
          </label>
        )}
        <label className="text-xs text-charcoal-600">Attempts (blank = unlimited)
          <input type="number" min={1} max={50} value={v.maxAttempts ?? ''} onChange={(e) => set('maxAttempts', num(e.target.value))} placeholder="Unlimited" className={input} />
        </label>
        <label className="text-xs text-charcoal-600">Result that counts
          <select value={v.scorePolicy} onChange={(e) => set('scorePolicy', e.target.value)} className={input}>
            <option value="best">Best score</option>
            <option value="latest">Latest attempt</option>
          </select>
        </label>
        <label className="text-xs text-charcoal-600">Time limit in minutes (blank = none)
          <input type="number" min={1} max={240} value={v.timeLimitMinutes ?? ''} onChange={(e) => set('timeLimitMinutes', num(e.target.value))} placeholder="No limit" className={input} />
        </label>
        <label className="text-xs text-charcoal-600">After submitting, show
          <select value={v.feedback} onChange={(e) => set('feedback', e.target.value)} className={input}>
            <option value="score">The score only</option>
            <option value="correctness">Right or wrong per question</option>
            <option value="full">Correct answers and explanations</option>
          </select>
        </label>
      </div>
      <div className="flex flex-wrap gap-x-5 gap-y-2 text-xs text-charcoal">
        {showRequired && (
          <label className="inline-flex items-center gap-1.5"><input type="checkbox" checked={!!v.required} onChange={(e) => set('required', e.target.checked)} /> Required (counts towards completion when the course requires assessments)</label>
        )}
        <label className="inline-flex items-center gap-1.5"><input type="checkbox" checked={!!v.shuffleQuestions} onChange={(e) => set('shuffleQuestions', e.target.checked)} /> Shuffle questions</label>
        <label className="inline-flex items-center gap-1.5"><input type="checkbox" checked={!!v.shuffleOptions} onChange={(e) => set('shuffleOptions', e.target.checked)} /> Shuffle answers</label>
        <label className="inline-flex items-center gap-1.5"><input type="checkbox" checked={v.allowRetakeAfterPass !== false} onChange={(e) => set('allowRetakeAfterPass', e.target.checked)} /> Allow retakes after a pass</label>
      </div>
      {v.feedback === 'full' && v.maxAttempts == null && (
        <p className="text-[11px] text-burgundy-600" id={`${idPrefix}-full-note`}>Showing correct answers with unlimited attempts lets learners pass by retaking. Prefer it for practice quizzes.</p>
      )}
    </div>
  )
}
