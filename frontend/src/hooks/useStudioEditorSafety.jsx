import { useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useSelector } from 'react-redux'
import UnsavedChangesDialog from '../components/cms/UnsavedChangesDialog'
import useUnsavedChangesGuard from './useUnsavedChangesGuard'
import { sameContent } from '../utils/editorState'
import { clearDraft, draftKey, loadDraft, saveDraft } from '../utils/editorDrafts'

// Platform hardening Batch B4: the Batch A/B editor protections for every
// other Studio record editor, in one place:
//   * `baseline` = the record as last loaded or saved; `dirty` while the form differs;
//   * the unsaved-changes guard (refresh, tab close, Studio links) with a
//     Keep editing / Discard dialog;
//   * a per-tab safety copy (wsf-editor-draft:<user>:<type>:<id|new>) offered
//     back when the editor is reopened; the workflow status is never restored from it.
// The editor calls markLoaded(form) when it loads a record and markSaved(form)
// after a successful save. `savedStatus` is the status the server holds.
// The workflow status is never taken from a browser copy (objects only;
// list-shaped editors such as the homepage modules have none).
function withStatus(value, current) {
  if (!value || Array.isArray(value) || typeof value !== 'object' || !current || !('status' in current)) return value
  return { ...value, status: current.status }
}

export default function useStudioEditorSafety({ type, id, isNew, form, setForm }) {
  const navigate = useNavigate()
  const userId = useSelector((s) => s.auth.user?.id)
  const key = useMemo(() => draftKey(userId, type, id), [userId, type, id])
  const [baseline, setBaseline] = useState(undefined)
  const [recovery, setRecovery] = useState(null)
  const [pendingNav, setPendingNav] = useState(null)
  const [lastId, setLastId] = useState(id)
  const [version, setVersion] = useState(null)
  const [conflict, setConflict] = useState(null)
  const [reloading, setReloading] = useState(false)
  const keyRef = useRef(key)
  useEffect(() => {
    keyRef.current = key
  })

  if (lastId !== id) {
    setLastId(id)
    setBaseline(undefined)
    setRecovery(null)
    setVersion(null)
    setConflict(null)
  }

  function offerRecovery(loaded, draftKeyNow) {
    const draft = loadDraft(draftKeyNow)
    if (draft && draft.form && !sameContent(withStatus(draft.form, loaded), loaded)) setRecovery(draft)
  }

  // A new record's blank form is its baseline.
  if (isNew && baseline === undefined && form) {
    setBaseline(form)
    offerRecovery(form, key)
  }

  const dirty = !!form && baseline !== undefined && !sameContent(form, baseline)

  useEffect(() => {
    if (!form || baseline === undefined || recovery) return undefined
    if (!dirty) {
      clearDraft(key)
      return undefined
    }
    const t = setTimeout(() => saveDraft(key, form), 500)
    return () => clearTimeout(t)
  }, [form, baseline, dirty, key, recovery])

  useUnsavedChangesGuard(dirty, (href) => setPendingNav(href))

  // `updatedAt` (optional) is the record version the editor sends back as
  // expectedUpdatedAt, so a save never silently overwrites a newer one.
  function markLoaded(loaded, updatedAt) {
    if (updatedAt !== undefined) setVersion(updatedAt || null)
    setBaseline(loaded)
    offerRecovery(loaded, keyRef.current)
    return loaded
  }

  // `saved` may be an updater (prev baseline => next) for editors that save
  // one part at a time (Navigation menus): the other parts stay unsaved.
  function markSaved(saved, updatedAt) {
    if (updatedAt !== undefined) setVersion(updatedAt || null)
    setConflict(null)
    setBaseline(saved)
    clearDraft(keyRef.current)
    return saved
  }

  // A 409 edit_conflict from the save: keep everything typed and say so.
  function handleConflict(err) {
    const body = err?.response?.data?.error
    if (err?.response?.status !== 409 || body?.code !== 'edit_conflict') return false
    setConflict({ currentUpdatedAt: body.details?.currentUpdatedAt || null, updatedBy: body.details?.updatedBy || null })
    return true
  }

  useEffect(() => {
    if (reloading && !dirty) window.location.reload()
  }, [reloading, dirty])

  const ui = (
    <>
      {recovery && (
        <div role="alert" className="mb-4 border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900">
          <p className="font-semibold">Unsaved changes from {new Date(recovery.savedAt).toLocaleString()} were found in this browser tab.</p>
          <div className="mt-2 flex flex-wrap gap-3">
            <button type="button" className="font-semibold underline" onClick={() => { setForm((cur) => withStatus(Array.isArray(recovery.form) ? recovery.form : { ...cur, ...recovery.form }, cur)); setRecovery(null) }}>
              Restore my unsaved changes
            </button>
            <button type="button" className="font-semibold underline" onClick={() => { clearDraft(key); setRecovery(null) }}>Discard them</button>
          </div>
        </div>
      )}
      {conflict && (
        <div role="alert" className="mb-4 border border-rose-300 bg-rose-50 p-4 text-sm text-rose-900">
          <p className="font-semibold">
            Someone else{conflict.updatedBy ? ` (${conflict.updatedBy})` : ''} saved this after you opened it, or it was saved in another tab.
          </p>
          <p className="mt-1">Your changes are still here and have not been saved.</p>
          <div className="mt-2 flex flex-wrap gap-3">
            <button type="button" className="font-semibold underline" onClick={() => { setVersion(conflict.currentUpdatedAt); setConflict(null) }}>
              Keep mine (the next save replaces the newer version)
            </button>
            <button type="button" className="font-semibold underline" onClick={() => { clearDraft(key); setBaseline(form); setReloading(true) }}>
              Discard mine and load the newer version
            </button>
          </div>
        </div>
      )}
      <UnsavedChangesDialog
        open={!!pendingNav}
        canSave={false}
        description="Your changes exist only in this browser and have not been saved to WSF yet. Keep editing and save them, or discard them and leave."
        onCancel={() => setPendingNav(null)}
        onDiscard={() => {
          const target = pendingNav
          clearDraft(key)
          setBaseline(form)
          setPendingNav(null)
          navigate(target)
        }}
      />
    </>
  )

  return { dirty, savedStatus: baseline?.status, version, markLoaded, markSaved, handleConflict, ui }
}
