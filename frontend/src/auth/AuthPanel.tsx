import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import {
  fetchSession,
  requestSignIn,
  verifyEmail,
  signOut,
} from '../api/auth'
import type { AuthSession } from '../api/auth'
import RegistrationForm from '../registration/RegistrationForm'
import './AuthPanel.css'

export default function AuthPanel({
  profilePage = false,
  supervisorId,
  submissionId,
  onSessionChange,
}: {
  profilePage?: boolean
  supervisorId?: number
  submissionId?: number
  onSessionChange?: (session: AuthSession | null) => void
}) {
  const [session, setSession] = useState<AuthSession | null>(null)
  useEffect(() => {
    onSessionChange?.(session)
  }, [session, onSessionChange])

  const [email, setEmail] = useState('')
  const [family, setFamily] = useState(() =>
    new URLSearchParams(window.location.hash.slice(1))
      .get('family') === '1'
  )
  const [open, setOpen] = useState(supervisorId !== undefined || submissionId !== undefined)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')

  const [token, setToken] = useState(() =>
    window.location.pathname === '/verify'
      ? new URLSearchParams(
          window.location.hash.slice(1),
        ).get('token') || ''
      : '',
  )

  useEffect(() => {
    let active = true

    fetchSession()
      .then((data) => {
        if (active) setSession(data)
      })
      .catch(() => {
        if (active) setSession({
          authenticated: false,
          email: null,
        })
      })

    return () => { active = false }
  }, [])

  const [inquirySupervisorId] = useState(() => {
    const value = new URLSearchParams(
      window.location.hash.slice(1),
    ).get('supervisor_id')

    if (!value || !/^-[1-9][0-9]*$/.test(value)) return undefined

    const id = Number(value)
    return Number.isSafeInteger(id) ? id : undefined
  })

  const [intakeSubmissionId] = useState(() => {
    const value = new URLSearchParams(
      window.location.hash.slice(1),
    ).get('submission_id')

    if (!value || !/^[1-9][0-9]*$/.test(value)) return undefined

    const id = Number(value)
    return Number.isSafeInteger(id) ? id : undefined
  })

  useEffect(() => {
    if (token) {
      window.history.replaceState(null, '', '/verify')
    }
  }, [token])

  async function handleRequest(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')
    setMessage('')

    try {
      const result = await requestSignIn(
        email.trim(),
        supervisorId ?? inquirySupervisorId,
        submissionId ?? intakeSubmissionId,
        family,
      )
      setMessage(result.message)
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  async function handleVerify() {
    setBusy(true)
    setError('')

    try {
      const result = await verifyEmail(token)
      setSession(result)
      setToken('')
      setOpen(false)
      window.location.assign(
        intakeSubmissionId !== undefined
          ? `/intake?submission_id=${intakeSubmissionId}`
          : inquirySupervisorId !== undefined
            ? `/inquiry?supervisor_id=${inquirySupervisorId}`
            : family ? '/' : '/profile'
      )
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  async function handleLogout() {
    setBusy(true)
    setError('')

    try {
      await signOut()
      setSession({ authenticated: false, email: null })
      setMessage('')
      setEmail('')
      setOpen(false)
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="auth-panel">
      {token ? (
        <div className="auth-form">
          <h2>Confirm sign-in</h2>
          <p>Continue to verify your email and sign in.</p>
          <button
            disabled={busy}
            onClick={handleVerify}
          >
            {busy ? 'Verifying...' : 'Confirm sign-in'}
          </button>
          <button
            disabled={busy}
            onClick={() => {
              setToken('')
              setError('')
              setOpen(true)
              window.history.replaceState(null, '', '/')
            }}
          >
            Request a new link
          </button>
        </div>
      ) : session?.authenticated ? (
        <div className="auth-toolbar">
          <span>{session.email}</span>
          {!profilePage && (
            <button
              onClick={() => window.location.assign('/profile')}
            >
              My Supervisor Profile
            </button>
          )}
          <button disabled={busy} onClick={handleLogout}>
            Sign out
          </button>
        </div>
      ) : (
        <>
          <div className="auth-toolbar">
            {!profilePage && supervisorId === undefined && submissionId === undefined && (
              <button onClick={() => {
                setOpen(!open || !family)
                setFamily(true)
                setMessage('')
                setError('')
              }}>
                {open && family ? 'Close' : 'Family Sign In'}
              </button>
            )}
            <button onClick={() => {
              setOpen(!open || family)
              setFamily(false)
              setMessage('')
              setError('')
            }}>
              {open && !family ? 'Close' : supervisorId !== undefined ? 'Sign In / Register' : 'Supervisor Sign In / Register'}
            </button>
          </div>

          {open && (
            <form
              className="auth-form"
              onSubmit={handleRequest}
            >
              <h2>{family ? 'Family Sign In' : supervisorId !== undefined ? 'Sign in or register' : 'Supervisor Sign In or Register'}</h2>
              <p>No password required.</p>

              <label htmlFor="auth-email">
                Email address
              </label>

              <input
                id="auth-email"
                type="email"
                autoComplete="email"
                placeholder="you@example.com"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                maxLength={254}
                required
              />

              <button type="submit" disabled={busy}>
                {busy ? 'Please wait...' : 'Continue with email'}
              </button>

              <small>
                We'll send you a secure sign-in link.
              </small>

              {message && <p role="status">{message}</p>}
            </form>
          )}
        </>
      )}

      {session?.authenticated && profilePage && (
        <RegistrationForm key={session.email} />
      )}

      {error && <p role="alert">{error}</p>}
    </section>
  )
}
