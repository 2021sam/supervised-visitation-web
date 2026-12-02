import BusinessSettings from '../settings/BusinessSettings'
import { useEffect, useState } from 'react'
import {
  resolveAdministratorAccess,
} from './reviewSignIn'
import type {
  AdministratorSession,
} from '../api/administration'
import { signOut } from '../api/auth'
import ApplicationQueue from './ApplicationQueue'
import ApplicationReview from './ApplicationReview'

export default function AdminPage() {
  const [session, setSession] =
    useState<AdministratorSession | null>(null)

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [selectedId, setSelectedId] =
    useState<number | null>(null)

  useEffect(() => {
    let active = true

    resolveAdministratorAccess()
      .then((result) => {
        if (active) {
          setSession(result.session)
          setSelectedId(result.verificationId)
        }
      })
      .catch((err: Error) => {
        if (active) setError(err.message)
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => { active = false }
  }, [])

  async function handleLogout() {
    setSession(null)
    setSelectedId(null)

    try {
      await signOut()
      window.location.assign('/')
    } catch (err) {
      setError((err as Error).message)
    }
  }

  return (
    <main className="admin-page">
      <h1>SVD Administration</h1>

      {loading ? (
        <p>Checking administrator access...</p>
      ) : !session?.authorized ? (
        <>
          <p role="alert">
            {error || 'Administrator access required.'}
          </p>
          <a href="/">Return to sign-in</a>
        </>
      ) : (
        <>
          <header className="admin-toolbar">
            <span>{session.email}</span>
            <button onClick={handleLogout}>
              Sign out
            </button>
          </header>

          <BusinessSettings />

          {selectedId === null ? (
            <ApplicationQueue onSelect={setSelectedId} />
          ) : (
            <ApplicationReview
              key={selectedId}
              verificationId={selectedId}
              onBack={() => setSelectedId(null)}
            />
          )}
        </>
      )}
    </main>
  )
}
