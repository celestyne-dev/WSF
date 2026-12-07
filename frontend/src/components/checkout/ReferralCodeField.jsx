import { useEffect, useState } from 'react'
import { fetchCheckoutSettings } from '../../api/checkout'
import { checkReferral } from '../../api/affiliates'
import { currentReferral, onReferralChange, setTypedReferral } from '../../utils/referral'

// Batch D6a: shows the referral that will go with this purchase (from a
// link or typed here) and lets the buyer change or remove it. A referral
// never changes the price; the server re-checks it at checkout.
export default function ReferralCodeField({ idPrefix = 'referral' }) {
  const [enabled, setEnabled] = useState(false)
  const [referral, setReferral] = useState(currentReferral())
  const [editing, setEditing] = useState(false)
  const [text, setText] = useState('')
  const [name, setName] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    let live = true
    fetchCheckoutSettings().then((s) => { if (live) setEnabled(!!s?.affiliateProgramEnabled) }).catch(() => {})
    const off = onReferralChange(setReferral)
    return () => { live = false; off() }
  }, [])

  useEffect(() => {
    let live = true
    if (enabled && referral?.code) {
      checkReferral(referral.code).then((r) => { if (live) setName(r?.valid ? r.affiliateName : null) }).catch(() => {})
    }
    return () => { live = false }
  }, [enabled, referral?.code])

  if (!enabled) return null

  async function apply(event) {
    event?.preventDefault()
    setError(null)
    const result = await checkReferral(text.trim()).catch(() => null)
    if (!result?.valid) {
      setError('That referral code isn’t valid.')
      return
    }
    setTypedReferral(result.code)
    setEditing(false)
    setText('')
  }

  return (
    <div className="mt-3 text-sm" data-testid="referral-field">
      {referral && !editing ? (
        <p className="text-charcoal-700">
          Referral: <strong>{referral.code}</strong>{name ? ` (${name})` : ''}.{' '}
          <button type="button" onClick={() => setEditing(true)} className="text-xs font-semibold text-burgundy-600 hover:underline">Change</button>{' '}
          <button type="button" onClick={() => setTypedReferral(null)} className="text-xs font-semibold text-burgundy-600 hover:underline">Remove</button>
        </p>
      ) : (
        <div className="flex flex-wrap items-end gap-2">
          <label htmlFor={`${idPrefix}-code`} className="block flex-1">
            <span className="text-xs font-medium text-charcoal-600">Referral code (optional)</span>
            <input id={`${idPrefix}-code`} value={text} onChange={(e) => setText(e.target.value)} autoComplete="off"
              className="mt-1 w-full border border-taupe-300 px-3 py-2 uppercase focus:border-burgundy-500 focus:outline-none" />
          </label>
          <button type="button" onClick={apply} disabled={!text.trim()} className="btn-secondary !py-2 disabled:opacity-60">Use code</button>
        </div>
      )}
      {error && <p className="mt-1 text-xs font-medium text-burgundy-700" role="alert">{error}</p>}
    </div>
  )
}
