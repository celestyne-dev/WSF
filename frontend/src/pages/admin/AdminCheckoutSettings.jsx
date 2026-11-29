import { useEffect, useState } from 'react'
import { toast } from 'react-toastify'
import { fetchCheckoutSettingsAdmin, saveCheckoutSettingsAdmin } from '../../api/adminCommerce'

// Studio > Shop > Checkout settings. Presentation and safe-bounded link
// lifetimes only: payment verification, token security and entitlement
// rules are not editable here.
const TEXTS = [
  ['checkoutHeading', 'Checkout heading'],
  ['checkoutIntro', 'Checkout introduction'],
  ['supportEmail', 'Customer support email'],
  ['confirmationHeading', 'Confirmation heading'],
  ['confirmationMessage', 'Confirmation message'],
  ['downloadInstructions', 'Download instructions'],
  ['recoveryIntro', 'Purchase recovery page text'],
  ['accountInvitation', 'Optional account invitation'],
  ['emailIntro', 'Purchase email introduction'],
]
const NUMBERS = [
  ['accessLinkDays', 'Emailed access link lifetime (days)'],
  ['recoveryLinkMinutes', 'Recovery link lifetime (minutes)'],
  ['downloadLinkMinutes', 'Download authorization lifetime (minutes)'],
]
const field = 'w-full border border-taupe-300 bg-white px-3 py-2 text-sm'

export default function AdminCheckoutSettings() {
  const [form, setForm] = useState(null)
  const [saving, setSaving] = useState(false)
  useEffect(() => { fetchCheckoutSettingsAdmin().then(setForm).catch(() => setForm(false)) }, [])
  if (form === null) return <p className="text-sm text-charcoal-600">Loading…</p>
  if (form === false) return <p className="text-sm text-burgundy-700">Couldn&apos;t load checkout settings.</p>

  async function save(e) {
    e.preventDefault()
    setSaving(true)
    const payload = { guestCheckoutEnabled: form.guestCheckoutEnabled }
    for (const [k] of TEXTS) payload[k] = form[k] || ''
    for (const [k] of NUMBERS) payload[k] = Number(form[k])
    try {
      setForm(await saveCheckoutSettingsAdmin(payload))
      toast.success('Checkout settings saved.')
    } catch (err) {
      toast.error(err?.response?.data?.error?.message || 'Couldn\'t save.')
    } finally {
      setSaving(false)
    }
  }
  return (
    <form onSubmit={save} className="max-w-3xl space-y-6">
      <div>
        <h1 className="font-serif text-2xl font-semibold text-charcoal">Checkout settings</h1>
        <p className="mt-1 text-sm text-charcoal-600">Guest checkout and digital delivery. Each premium resource also chooses its own checkout mode in its editor.</p>
      </div>
      <label className="flex items-start gap-2 text-sm">
        <input type="checkbox" className="mt-1" checked={form.guestCheckoutEnabled} onChange={(e) => setForm({ ...form, guestCheckoutEnabled: e.target.checked })} />
        <span>Allow guest checkout for resources set to &quot;Guest checkout allowed&quot;. Turning this off makes every purchase require an account.</span>
      </label>
      <div className="grid gap-4 sm:grid-cols-3">
        {NUMBERS.map(([k, label]) => (
          <label key={k} className="text-xs text-charcoal-600">{label}
            <input type="number" className={field} min={form.bounds[k].min} max={form.bounds[k].max} value={form[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value })} />
            <span className="text-[11px]">{form.bounds[k].min}–{form.bounds[k].max}, default {form.bounds[k].default}</span>
          </label>
        ))}
      </div>
      {TEXTS.map(([k, label]) => (
        <label key={k} className="block text-xs text-charcoal-600">{label}
          {k === 'supportEmail' || k.endsWith('Heading')
            ? <input className={field} value={form[k] || ''} maxLength={k === 'supportEmail' ? 255 : 1000} onChange={(e) => setForm({ ...form, [k]: e.target.value })} />
            : <textarea rows={2} className={field} value={form[k] || ''} maxLength={1000} onChange={(e) => setForm({ ...form, [k]: e.target.value })} />}
        </label>
      ))}
      <button type="submit" disabled={saving} className="btn-primary disabled:opacity-60">{saving ? 'Saving…' : 'Save'}</button>
    </form>
  )
}
