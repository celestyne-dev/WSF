import { useState } from 'react'
import { Link, useLocation, useParams, useSearchParams } from 'react-router-dom'
import { useDispatch, useSelector } from 'react-redux'
import { confirmEmailVerification, resendEmailVerification } from '../api/auth'
import { logout } from '../features/auth/authSlice'
import useSeo from '../hooks/useSeo'
import PageHeader from '../components/ui/PageHeader'

// Batch 4 corrections: first-party email verification.
//  /verify-email          "check your inbox" + resend (signed in)
//  /verify-email/:token   the emailed link. Opening it does nothing: the
//                         person enters the account password and presses the
//                         button (so neither a mail scanner nor the owner of
//                         an inbox someone else registered can verify it).
//                         Every session then ends: sign in again.
export default function VerifyEmailPage() {
  const { token } = useParams()
  const location = useLocation()
  const [params] = useSearchParams()
  // Where to go after signing in again: the course the person registered
  // from (?next= in the emailed link, or the same tab's state). Only an
  // internal /learning/ path is ever followed.
  const nextRaw = params.get('next') || location.state?.from
  const next = typeof nextRaw === 'string' && /^\/learning\/[a-z0-9][a-z0-9-]*(\?enroll=1)?$/.test(nextRaw) ? nextRaw : null
  const dispatch = useDispatch()
  const user = useSelector((s) => s.auth.user)
  const accessToken = useSelector((s) => s.auth.accessToken)
  const [state, setState] = useState({ phase: 'idle', message: location.state?.sendFailed ? 'We couldn’t send the email just now. Please use “Send a new link”.' : '' })
  useSeo({ title: 'Confirm your email | Women Shaping Futures', robots: 'noindex, nofollow' })

  const [password, setPassword] = useState('')

  async function confirm(e) {
    e?.preventDefault()
    setState({ phase: 'working', message: '' })
    const res = await confirmEmailVerification(token, password)
    if (!res.success) return setState({ phase: 'failed', message: res.message })
    setPassword('')
    dispatch(logout()) // the server ended every session
    return setState({ phase: 'done', message: '' })
  }

  async function resend() {
    setState({ phase: 'working', message: '' })
    const res = await resendEmailVerification()
    setState({ phase: 'idle', message: res.success ? (res.result === 'already_verified' ? 'Your email address is already confirmed.' : 'We’ve emailed you a new link. It works once, for 24 hours.') : res.message })
  }

  const link = 'font-semibold text-burgundy-600 hover:underline'
  return (
    <div>
      <PageHeader eyebrow="Your account" title="Confirm your email" />
      <div className="container-editorial max-w-lg py-12 text-center">
        {token ? (
          state.phase === 'done' ? (
            <p role="status" className="text-lg font-semibold text-charcoal">
              Your email address is confirmed. For your security we’ve signed you out everywhere.{' '}
              <Link to="/login" state={next ? { from: next } : undefined} className={link}>{next ? 'Sign in and continue to your course' : 'Sign in again'}</Link>
            </p>
          ) : (
            <>
              <form onSubmit={confirm} className="mx-auto max-w-sm text-left">
                <p className="text-charcoal-600">Enter your Women Shaping Futures password to confirm this is your email address.</p>
                <label htmlFor="verify-password" className="mt-4 block text-xs font-semibold uppercase tracking-wide text-charcoal-600">Password</label>
                <input id="verify-password" type="password" required autoComplete="current-password" value={password}
                  onChange={(e) => setPassword(e.target.value)} className="mt-1.5 w-full border border-taupe-300 px-3 py-2.5 text-sm" />
                <button type="submit" disabled={state.phase === 'working' || !password} className="btn-primary mt-4 w-full disabled:opacity-60">
                  {state.phase === 'working' ? 'Confirming…' : 'Confirm my email address'}
                </button>
                <p className="mt-3 text-xs text-charcoal-600">
                  Didn’t create this account, or forgot the password? <Link to="/forgot-password" className={link}>Reset the password</Link> — that also confirms the address.
                </p>
              </form>
              {state.phase === 'failed' && (
                <p role="alert" className="mt-4 text-sm text-rose-700">
                  {state.message} {accessToken ? 'You can ask for a new link below.' : <>Sign in to ask for a new link. <Link to="/login" className={link}>Sign in</Link></>}
                </p>
              )}
            </>
          )
        ) : (
          <p className="text-charcoal-600">
            {user?.email ? <>We sent a confirmation link to <strong>{user.email}</strong>.</> : 'We sent you a confirmation link.'}{' '}
            Open it and press the button to finish setting up your account. The link works for 24 hours.
          </p>
        )}
        {accessToken && state.phase !== 'done' && (!token || state.phase === 'failed') && (
          <button type="button" onClick={resend} disabled={state.phase === 'working'} className="btn-secondary mt-6 disabled:opacity-60">
            Send a new link
          </button>
        )}
        <p role="status" aria-live="polite" className="mt-4 text-sm text-charcoal-600">{state.message}</p>
      </div>
    </div>
  )
}
