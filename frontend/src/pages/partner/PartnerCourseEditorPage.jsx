// Batch D3b: a learning partner edits its own draft course.
// Reuses the Studio curriculum editor, materials section and media picker
// (via LearningEditorApiContext) against the partner portal API, so the same
// validation, limits, edit-conflict checks and unsaved-change protection
// apply. Commercial and publishing settings are not on this screen: WSF sets
// them in Studio after approval.
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useSelector } from 'react-redux'
import { toast } from 'react-toastify'
import { Save, Send, Undo2 } from 'lucide-react'
import {
  CompletionRulesSection, CurriculumEditor, FinalAssessmentSection, LearningMaterialsSection, Section, Field,
} from '../admin/AdminLearningProgramEditor'
import PartnerMediaManager from '../../components/partner/PartnerMediaManager'
import { describeLimitProblems, questionProblems, quizSettingProblems } from '../../utils/contentLimits'
import { FINAL_ASSESSMENT_MAX_QUESTIONS } from '../../constants/contentLimits'
import { AUDIENCE_TYPES, DELIVERY_MODES, DIFFICULTY_LEVELS, DURATION_UNITS, LIMITS, PROGRAM_TYPES, inputClass } from '../../constants/learningEditor'
import { modulesToForm, toForm } from '../../utils/learningProgramForm'
import { LearningEditorApiContext } from '../../components/learning/learningEditorApi'
import { LearningMaterialsContext } from '../../components/learning/learningMaterialsContext'
import ArticleBlockEditor from '../../components/cms/ArticleBlockEditor'
import LineListField from '../../components/cms/LineListField'
import MediaPicker from '../../components/cms/MediaPicker'
import UnsavedChangesDialog from '../../components/cms/UnsavedChangesDialog'
import PageLoader from '../../components/ui/PageLoader'
import useUnsavedChangesGuard from '../../hooks/useUnsavedChangesGuard'
import useSeo from '../../hooks/useSeo'
import { clearDraft, draftKey, loadDraft, saveDraft } from '../../utils/editorDrafts'
import { describeSaveError } from '../../utils/editorErrors'
import { sameContent } from '../../utils/editorState'
import { formatDate } from '../../utils/format'
import { REVIEW_ACTION_LABELS, REVIEW_LABELS, partnerCanEdit, partnerDetailsPayload } from '../../utils/partnerCourseForm'
import {
  deletePartnerMaterial, renamePartnerMaterial,
  fetchPartnerMaterials, fetchPartnerMedia, fetchPartnerProgram, fetchPartnerReview, savePartnerCurriculum,
  submitPartnerProgram, updatePartnerProgram, uploadPartnerMaterial, uploadPartnerMedia, withdrawPartnerProgram,
} from '../../api/partnerPortal'

export default function PartnerCourseEditorPage() {
  const { partnerId, programId } = useParams()
  const navigate = useNavigate()
  const userId = useSelector((s) => s.auth.user?.id)
  useSeo({ title: 'Edit course | Learning partner | Women Shaping Futures', robots: 'noindex, nofollow' })

  const [program, setProgram] = useState(undefined)
  const [form, setForm] = useState(undefined)
  const [formBaseline, setFormBaseline] = useState(undefined)
  const [version, setVersion] = useState(null)
  const [modules, setModules] = useState([])
  const [modulesBaseline, setModulesBaseline] = useState([])
  const [curriculumVersion, setCurriculumVersion] = useState(null)
  const [materials, setMaterials] = useState([])
  const [review, setReview] = useState(null)
  const [saving, setSaving] = useState(false)
  const [saveError, setSaveError] = useState(null)
  const [loadError, setLoadError] = useState(null)
  const [recovery, setRecovery] = useState(null)
  const [pendingNav, setPendingNav] = useState(null)
  const [submitNote, setSubmitNote] = useState('')
  const curriculumSaveRef = useRef(null)

  const api = useMemo(() => ({
    partner: true,
    fetchProgram: (id) => fetchPartnerProgram(partnerId, id),
    saveCurriculum: (id, mods, opts) => savePartnerCurriculum(partnerId, id, mods, opts),
    fetchMaterials: (id) => fetchPartnerMaterials(partnerId, id),
    uploadMaterial: (id, file, title) => uploadPartnerMaterial(partnerId, id, file, title),
    renameMaterial: (id, materialId, title) => renamePartnerMaterial(partnerId, id, materialId, title),
    deleteMaterial: (id, materialId) => deletePartnerMaterial(partnerId, id, materialId),
    fetchMedia: (params) => fetchPartnerMedia(partnerId, params),
    uploadMedia: (file, meta) => uploadPartnerMedia(partnerId, file, meta),
  }), [partnerId])

  const key = useMemo(() => draftKey(userId, 'partner-program', programId), [userId, programId])
  const editable = program ? partnerCanEdit(program.reviewStatus) : false
  const formDirty = form !== undefined && formBaseline !== undefined && !sameContent(form, formBaseline)
  const curriculumDirty = !sameContent(modules, modulesBaseline)
  const dirty = editable && (formDirty || curriculumDirty)

  function applyProgram(saved) {
    const loaded = toForm(saved)
    setProgram(saved)
    setFormBaseline(loaded)
    setVersion(saved.updatedAt || null)
    return loaded
  }

  function applyCurriculum(saved, { discard = false, submitted = null } = {}) {
    const loaded = modulesToForm(saved)
    setModulesBaseline(loaded)
    setCurriculumVersion(saved.curriculumVersion || null)
    setModules((cur) => (discard || !submitted || sameContent(cur, submitted) ? loaded : cur))
  }

  async function loadReview() {
    try {
      setReview(await fetchPartnerReview(partnerId, programId))
    } catch {
      setReview(null)
    }
  }

  async function loadMaterials() {
    try {
      setMaterials(await fetchPartnerMaterials(partnerId, programId))
    } catch {
      setMaterials([])
    }
  }

  useEffect(() => {
    let active = true
    fetchPartnerProgram(partnerId, programId)
      .then((p) => {
        if (!active) return
        const loaded = applyProgram(p)
        setForm(loaded)
        const mods = modulesToForm(p)
        setModules(mods)
        setModulesBaseline(mods)
        setCurriculumVersion(p.curriculumVersion || null)
        const draft = loadDraft(key)
        if (draft?.form && !sameContent(draft.form, loaded)) setRecovery(draft)
      })
      .catch((err) => active && setLoadError(err?.response?.status === 404 ? 'This course was not found in your organization.' : describeSaveError(err, 'loading the course').message))
    fetchPartnerMaterials(partnerId, programId).then((m) => active && setMaterials(m)).catch(() => {})
    fetchPartnerReview(partnerId, programId).then((r) => active && setReview(r)).catch(() => {})
    return () => { active = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [partnerId, programId])

  // Draft recovery: unsaved course details are kept in this tab's session storage.
  useEffect(() => {
    if (!key || !formDirty) return
    saveDraft(key, form, version)
  }, [key, form, formDirty, version])

  useUnsavedChangesGuard(dirty, (href) => setPendingNav(href))

  const updateField = (field, value) => setForm((prev) => ({ ...prev, [field]: value }))
  const toggleAudience = (a) => updateField('audience', form.audience.includes(a) ? form.audience.filter((x) => x !== a) : [...form.audience, a])

  async function saveDetails() {
    if (!form.title.trim()) {
      toast.error('Give the course a title.')
      return false
    }
    const problems = [
      ...questionProblems(form.finalAssessmentQuestions, FINAL_ASSESSMENT_MAX_QUESTIONS, 'Final assessment'),
      ...quizSettingProblems(form.finalAssessmentSettings, 'Final assessment settings'),
    ]
    if (problems.length) {
      toast.error(describeLimitProblems(problems, 'Course'))
      return false
    }
    setSaving(true)
    setSaveError(null)
    try {
      const saved = await updatePartnerProgram(partnerId, programId, partnerDetailsPayload(form), version)
      const loaded = applyProgram(saved)
      setForm(loaded)
      if (key) clearDraft(key)
      toast.success('Course details saved.')
      return true
    } catch (err) {
      const info = describeSaveError(err, 'saving the course details')
      setSaveError(info.message)
      toast.error(info.message)
      return false
    } finally {
      setSaving(false)
    }
  }

  async function saveAll() {
    if (formDirty && !(await saveDetails())) return false
    if (curriculumDirty && !(await curriculumSaveRef.current?.())) return false
    return true
  }

  async function submit() {
    if (dirty) {
      toast.error('Save your changes before submitting.')
      return
    }
    try {
      await submitPartnerProgram(partnerId, programId, submitNote)
      setSubmitNote('')
      setProgram(await fetchPartnerProgram(partnerId, programId))
      await loadReview()
      toast.success('Submitted to WSF for review.')
    } catch (err) {
      toast.error(describeSaveError(err, 'submitting the course').message)
    }
  }

  async function withdraw() {
    try {
      await withdrawPartnerProgram(partnerId, programId)
      setProgram(await fetchPartnerProgram(partnerId, programId))
      await loadReview()
      toast.info('Withdrawn from review. You can edit it again.')
    } catch (err) {
      toast.error(describeSaveError(err, 'withdrawing the course').message)
    }
  }

  if (loadError) {
    return (
      <div className="space-y-3">
        <p className="text-sm text-charcoal-700" role="alert">{loadError}</p>
        <Link to={`/account/partner/${partnerId}?tab=courses`} className="text-sm font-semibold text-burgundy-600 hover:underline">Back to your courses</Link>
      </div>
    )
  }
  if (!form || !program) return <PageLoader />

  const lastChanges = [...(review?.history || [])].reverse().find((h) => h.action === 'changes_requested')

  return (
    <LearningEditorApiContext.Provider value={api}>
      <div className="space-y-6" data-partner-course-editor>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <Link to={`/account/partner/${partnerId}?tab=courses`} className="text-xs font-semibold text-burgundy-600 hover:underline">← Your courses</Link>
            <h2 className="mt-1 font-serif text-2xl font-semibold text-charcoal">{program.title}</h2>
            <p className="mt-1 text-sm text-charcoal-600" data-review-status>{REVIEW_LABELS[program.reviewStatus] || program.reviewStatus}</p>
          </div>
          {editable && (
            <button type="button" onClick={saveAll} disabled={!dirty || saving} className="btn-primary !px-4 !py-2 text-xs disabled:opacity-50">
              <Save size={14} /> {saving ? 'Saving…' : 'Save changes'}
            </button>
          )}
        </div>

        {!editable && (
          <div className="border border-taupe-200 bg-cream p-3 text-sm text-charcoal-700" role="status">
            {program.reviewStatus === 'submitted' && 'This course is with WSF for review, so it is locked. Withdraw it to make changes.'}
            {program.reviewStatus === 'approved' && 'WSF has approved this version. WSF sets up pricing and publishes it; it stays locked so the approved version is the one that goes live.'}
            {program.reviewStatus === 'published' && 'This course is live. Published courses can\'t be edited here; contact WSF to request a revision.'}
          </div>
        )}
        {program.reviewStatus === 'changes_requested' && lastChanges?.notes && (
          <div className="border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900" role="status" data-requested-changes>
            <p className="font-semibold">WSF asked for changes</p>
            <p className="mt-1 whitespace-pre-line">{lastChanges.notes}</p>
          </div>
        )}
        {recovery && editable && (
          <div className="border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900" role="status">
            Unsaved course details from earlier in this tab were found.{' '}
            <button type="button" className="font-semibold underline" onClick={() => { setForm(recovery.form); setRecovery(null) }}>Restore them</button>{' '}
            <button type="button" className="font-semibold underline" onClick={() => { if (key) clearDraft(key); setRecovery(null) }}>Discard</button>
          </div>
        )}
        {saveError && <p role="alert" className="text-sm text-rose-700">{saveError}</p>}

        <fieldset disabled={!editable} className="space-y-6 disabled:opacity-80">
          <Section title="Course details" description="What learners see about the course. WSF sets the price, access, instructor listing and certificate.">
            <Field label="Title">
              <input value={form.title} maxLength={LIMITS.title} onChange={(e) => updateField('title', e.target.value)} className={inputClass} />
            </Field>
            <Field label="Subtitle" hint="optional">
              <input value={form.subtitle} maxLength={LIMITS.subtitle} onChange={(e) => updateField('subtitle', e.target.value)} className={inputClass} />
            </Field>
            <Field label="Short description" hint="optional, used in listings">
              <textarea rows={2} value={form.shortDescription} onChange={(e) => updateField('shortDescription', e.target.value)} className={inputClass} />
            </Field>
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <Field label="Type">
                <select value={form.programType} onChange={(e) => updateField('programType', e.target.value)} className={inputClass}>
                  {PROGRAM_TYPES.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
                </select>
              </Field>
              <Field label="Delivery mode">
                <select value={form.deliveryMode} onChange={(e) => updateField('deliveryMode', e.target.value)} className={inputClass}>
                  {DELIVERY_MODES.map((d) => <option key={d.value} value={d.value}>{d.label}</option>)}
                </select>
              </Field>
            </div>
            <MediaPicker label="Cover image (your organization's uploads)" aspect={4 / 3} value={form.heroMedia} onChange={(media) => updateField('heroMedia', media)} />
          </Section>

          <Section title="Overview">
            <ArticleBlockEditor blocks={form.overview} onChange={(v) => updateField('overview', v)} />
          </Section>

          <Section title="Outcomes, skills and level">
            <Field label="Difficulty level">
              <select value={form.difficultyLevel} onChange={(e) => updateField('difficultyLevel', e.target.value)} className={inputClass}>
                <option value="">— None —</option>
                {DIFFICULTY_LEVELS.map((d) => <option key={d} value={d}>{d.replace('_', ' ')}</option>)}
              </select>
            </Field>
            <Field label="Audience">
              <div className="flex flex-wrap gap-3">
                {AUDIENCE_TYPES.map((a) => (
                  <label key={a} className="flex items-center gap-1.5 text-sm text-charcoal-600">
                    <input type="checkbox" checked={form.audience.includes(a)} onChange={() => toggleAudience(a)} />
                    {a.replace('_', ' ')}
                  </label>
                ))}
              </div>
            </Field>
            <LineListField label="Learning outcomes" hint="one per line" value={form.learningOutcomes} onChange={(v) => updateField('learningOutcomes', v)} maxItems={LIMITS.learningOutcomes} maxLength={LIMITS.outcomeLength} />
            <LineListField label="Skills learners build" hint="one per line" value={form.skills} onChange={(v) => updateField('skills', v)} maxItems={LIMITS.skills} maxLength={LIMITS.skillLength} />
            <LineListField label="Prerequisites" hint="one per line, optional" value={form.prerequisites} onChange={(v) => updateField('prerequisites', v)} rows={2} />
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <Field label="Duration" hint="optional">
                <input type="number" min="1" value={form.durationValue} onChange={(e) => updateField('durationValue', e.target.value)} className={inputClass} />
              </Field>
              <Field label="Duration unit">
                <select value={form.durationUnit} onChange={(e) => updateField('durationUnit', e.target.value)} className={inputClass}>
                  <option value="">— None —</option>
                  {DURATION_UNITS.map((u) => <option key={u} value={u}>{u}</option>)}
                </select>
              </Field>
            </div>
          </Section>

          <FinalAssessmentSection form={form} updateField={updateField} />
          <CompletionRulesSection form={form} updateField={updateField} isNew={false} partner />
          <p className="text-xs text-charcoal-600">Certificates are WSF's decision and are off unless WSF approves them for this course.</p>
        </fieldset>

        {editable ? (
          <LearningMaterialsContext.Provider value={{ programId, materials }}>
            <LearningMaterialsSection programId={programId} materials={materials} reload={loadMaterials} />
            <CurriculumEditor programId={programId} programTitle={form.title} modules={modules} setModules={setModules} dirty={curriculumDirty}
              version={curriculumVersion} saveRef={curriculumSaveRef} onSaved={(saved, opts) => applyCurriculum(saved, opts)} />
          </LearningMaterialsContext.Provider>
        ) : (
          <Section title="Curriculum">
            <ol className="space-y-1 text-sm text-charcoal-700">
              {modules.map((m, i) => (
                <li key={m.id || i}><span className="font-semibold">{m.title}</span> · {(m.lessons || []).length} lessons</li>
              ))}
            </ol>
          </Section>
        )}

        <Section title="Your organization's images" description="Describe images for screen readers, or delete ones nothing uses. Only your organization's uploads are listed.">
          <PartnerMediaManager partnerId={partnerId} disabled={!editable} />
        </Section>

        <Section title="Review by WSF" description="WSF checks every course before it is published: content, accessibility, media rights and learning claims. Approval applies to the exact version you submit.">
          {editable && (
            <div className="space-y-2">
              <textarea rows={2} value={submitNote} onChange={(e) => setSubmitNote(e.target.value)} maxLength={2000}
                placeholder="Note for the reviewer (optional)" aria-label="Note for the reviewer" className={inputClass} />
              <button type="button" onClick={submit} disabled={dirty} className="btn-primary !px-4 !py-2 text-xs disabled:opacity-50" data-submit-review>
                <Send size={14} /> Submit for review
              </button>
              {dirty && <p className="text-xs text-charcoal-600">Save your changes first.</p>}
            </div>
          )}
          {program.reviewStatus === 'submitted' && (
            <button type="button" onClick={withdraw} className="btn-secondary !px-4 !py-2 text-xs"><Undo2 size={14} /> Withdraw from review</button>
          )}
          {review?.history?.length > 0 && (
            <ol className="mt-3 space-y-1 text-xs text-charcoal-600" aria-label="Review history">
              {[...review.history].reverse().map((h, i) => (
                <li key={i}>{formatDate(h.at || h.createdAt)} · {REVIEW_ACTION_LABELS[h.action] || h.action}{h.notes ? ` — ${h.notes}` : ''}</li>
              ))}
            </ol>
          )}
        </Section>

        <UnsavedChangesDialog
          open={!!pendingNav}
          saving={saving}
          onCancel={() => setPendingNav(null)}
          onDiscard={() => { const target = pendingNav; setPendingNav(null); if (key) clearDraft(key); setFormBaseline(form); setModulesBaseline(modules); navigate(target) }}
          onSave={async () => { const target = pendingNav; if (await saveAll()) { setPendingNav(null); navigate(target) } }}
        />
      </div>
    </LearningEditorApiContext.Provider>
  )
}
