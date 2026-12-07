import { useEffect, useState } from 'react'
import { useSelector } from 'react-redux'
import { toast } from 'react-toastify'
import { errorMessage, fetchActivation, saveActivation } from '../../api/adminPartners'
import { hasPermission } from '../../utils/permissions'

// Settings > Payments: the commerce activation switches (moved here from
// Studio Finance). Every commercial feature stays off until the owner has
// confirmed its prerequisites; the server refuses a switch whose
// prerequisite is missing and audits every change. Staff without
// finance.manage see the switches read-only; without finance access the
// panel is not shown at all.
export default function CommerceActivationPanel() {
  const user = useSelector((s) => s.auth.user)
  const canManage = hasPermission(user, 'finance.manage')
  const [flags, setFlags] = useState(null)
  const load = () => fetchActivation().then(setFlags).catch(() => setFlags(false))
  useEffect(() => { load() }, [])
  if (flags === false) return null
  return (
    <section aria-label="Commerce activation" className="mt-8 border-t border-taupe-200 pt-6">
      <h2 className="font-serif text-xl text-charcoal">Commerce activation</h2>
      <p className="mt-1 max-w-3xl text-sm text-charcoal-600">Partner checkout, partner and affiliate payments and related features stay off until their prerequisites (contract, payment-provider authorisation, tax advice) are confirmed by the owner. Every change is audited.</p>
      {flags === null && <p className="mt-3 text-sm text-charcoal-600">Loading…</p>}
      {Array.isArray(flags) && (
        <ul className="mt-3 divide-y divide-taupe-200 border border-taupe-200">
          {flags.map((f) => (
            <li key={f.key} className="flex items-center justify-between gap-2 px-3 py-2 text-sm">
              <span>{f.label}{f.blockedReason && <span className="block text-xs text-charcoal-500">{f.blockedReason}</span>}</span>
              <label className="inline-flex items-center gap-2">
                <input type="checkbox" aria-label={f.label} checked={f.enabled} disabled={!canManage || Boolean(f.blockedReason)}
                  onChange={async (e) => {
                    const next = e.target.checked
                    if (next && !window.confirm(`Switch on "${f.label}"? Only do this once its prerequisites are approved.`)) return
                    try {
                      setFlags(await saveActivation({ [f.key]: next }))
                      toast.success('Saved.')
                    } catch (err) {
                      toast.error(errorMessage(err))
                    }
                  }} />
                {f.enabled ? 'On' : 'Off'}
              </label>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
