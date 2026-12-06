import { Archive, Save } from 'lucide-react'

// Platform hardening Batch B4: the shared Publishing buttons for Studio record
// editors. Previously "Save draft" on a LIVE record sent status "draft" and
// took it offline on every save. Now:
//   * new record: Save draft / Publish (unchanged);
//   * existing record: "Save changes" keeps the saved status; Publish,
//     Switch to draft (take offline) and the end action (Archive, Close,
//     Expire, ...) are separate and the destructive ones are confirmed.
export default function PublishingActions({
  isNew, savedStatus, dirty, saving, disabled = false, onSave,
  liveStatus = 'published', offlineStatus = 'draft', publishLabel = 'Publish',
  endAction = { status: 'archived', label: 'Archive' }, recordLabel = 'this item',
  liveNote = ' (live on the site)', offlineLabel = 'Switch to draft (take offline)',
  offlineConfirm = null, statusLabels = null,
}) {
  const busy = saving || disabled
  const live = savedStatus === liveStatus
  if (isNew) {
    return (
      <div className="space-y-2">
        <button type="button" onClick={() => onSave(offlineStatus)} disabled={busy} className="btn-secondary w-full !py-2 text-xs disabled:opacity-60">
          <Save size={13} /> {saving ? 'Saving…' : 'Save draft'}
        </button>
        <button type="button" onClick={() => onSave(liveStatus)} disabled={busy} className="btn-primary w-full !py-2 text-xs disabled:opacity-60">
          {publishLabel}
        </button>
      </div>
    )
  }
  return (
    <div className="space-y-2">
      <p className="text-xs text-charcoal-600">
        Status: <strong>{statusLabels?.[savedStatus] || (savedStatus || '').replace(/_/g, ' ')}</strong>{live ? liveNote : ''}
      </p>
      <button type="button" onClick={() => onSave(undefined)} disabled={busy || !dirty} className="btn-primary w-full !py-2 text-xs disabled:opacity-60">
        <Save size={13} /> {saving ? 'Saving…' : dirty ? 'Save changes' : 'All changes saved'}
      </button>
      {!live && (
        <button type="button" onClick={() => onSave(liveStatus)} disabled={busy} className="btn-secondary w-full !py-2 text-xs disabled:opacity-60">
          {dirty ? `Save and ${publishLabel.toLowerCase()}` : publishLabel}
        </button>
      )}
      {live && (
        <button type="button" disabled={busy} className="w-full py-2 text-xs font-semibold text-charcoal-600 hover:underline disabled:opacity-60"
          onClick={() => { if (window.confirm(offlineConfirm || `Take ${recordLabel} offline? Visitors will no longer see it until it is published again.`)) onSave(offlineStatus) }}>
          {dirty ? `Save and ${offlineLabel.charAt(0).toLowerCase()}${offlineLabel.slice(1)}` : offlineLabel}
        </button>
      )}
      {endAction && savedStatus !== endAction.status && (
        <button type="button" disabled={busy} className="btn-secondary w-full !py-2 text-xs disabled:opacity-60"
          onClick={() => { if (window.confirm(`${endAction.label} ${recordLabel}?${endAction.note ? ` ${endAction.note}` : ''}`)) onSave(endAction.status) }}>
          {endAction.status === 'archived' && <Archive size={13} />} {dirty ? `Save and ${endAction.label.toLowerCase()}` : endAction.label}
        </button>
      )}
    </div>
  )
}
