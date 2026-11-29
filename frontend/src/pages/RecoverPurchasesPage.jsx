import { useEffect, useState } from 'react'
import { fetchCheckoutSettings, requestPurchaseRecovery } from '../api/checkout'
import useSeo from '../hooks/useSeo'
import { RECOVERY_MESSAGE } from '../utils/checkout'

// Purchase recovery without an account. The answer is always the same,
// whether or not the address has purchases (no enumeration).
export default function RecoverPurchasesPage() {
  const [email, setEmail] = useState('')
  const [state, setState] = useState('idle')
  const [error, setError] = useState(null)
  const [intro, setIntro] = useState('')

  useSeo({ title: 'Recover your purchases | Women Shaping Futures',
    description: 'Get a secure link to download purchases made without an account.' })

  useEffect(() => {
    fetchCheckoutSettings().then((s) => setIntro(s.recoveryIntro || '')).catch(() => {})
  }, [])

  async function submit(e) {
    e.preventDefault()
    if (state === 'sending') return
    setError(null)
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
      setError('Please enter a valid email address.')
      return
    }
    setState('sending')
    try {
      await requestPurchaseRecovery(email)
      setState('sent')
    } catch (err) {
      setState('idle')
      setError(err?.response?.status === 429
        ? 'Too many requests. Please wait a few minutes and try again.'
        : 'Something went wrong. Please try again.')
    }
  }

  return (
    <div className="container-editorial max-w-xl py-14">
      <h1 className="font-serif text-3xl font-semibold text-charcoal">Recover your purchases</h1>
      <p className="mt-3 text-charcoal-600">
        {intro || 'Bought something without an account? Enter the email address you used at checkout and we\'ll email you a secure link to your downloads.'}
      </p>
      {state === 'sent' ? (
        <p role="status" className="mt-8 border border-taupe-200 bg-white p-5 text-charcoal">{RECOVERY_MESSAGE}</p>
      ) : (
        <form onSubmit={submit} noValidate className="mt-8">
          <label htmlFor="recover-email" className="mb-1 block text-sm font-medium text-charcoal">Email address</label>
          <input id="recover-email" type="email" autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)}
            aria-invalid={Boolean(error)} aria-describedby={error ? 'recover-error' : undefined}
            className="w-full border border-taupe-300 bg-white px-3 py-2.5 text-sm focus:border-burgundy-500 focus:outline-none" />
          {error && <p id="recover-error" role="alert" className="mt-1 text-xs font-medium text-burgundy-700">{error}</p>}
          <button type="submit" disabled={state === 'sending'} className="btn-primary mt-5 disabled:opacity-60">
            {state === 'sending' ? 'Sending…' : 'Send me a secure link'}
          </button>
        </form>
      )}
    </div>
  )
}
