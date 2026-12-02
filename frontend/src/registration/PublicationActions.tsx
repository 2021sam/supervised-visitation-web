import './Agreement.css'
import ReactMarkdown from 'react-markdown'
import { useEffect, useState } from 'react'
import {
  fetchAgreement,
  acceptAgreement,
} from '../api/agreements'
import type { ProviderAgreement } from '../api/agreements'

interface Props {
  status: string
  disabled: boolean
  onAgreementChange: (accepted: boolean) => void
}

export default function PublicationActions({
  status,
  disabled,
  onAgreementChange,
}: Props) {
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [agreement, setAgreement] =
    useState<ProviderAgreement | null>(null)
  const [accepted, setAccepted] = useState(false)
  const [consent, setConsent] = useState(false)

  useEffect(() => {
    if (status === 'deleted') return

    let active = true

    fetchAgreement()
      .then(data => {
        if (active) {
          setAgreement(data)
          onAgreementChange(data.accepted)
        }
      })
      .catch((err: Error) => {
        if (active) setError(err.message)
      })

    return () => { active = false }
  }, [status])

  const canPublish = Boolean(
    agreement &&
    (agreement.accepted || (accepted && consent))
  )

  async function saveAgreement() {
    if (!agreement || !canPublish) return

    setBusy(true)
    setMessage('')
    setError('')

    try {
      await acceptAgreement(agreement)
      const saved = await fetchAgreement()
      setAgreement(saved)
      onAgreementChange(saved.accepted)
      setMessage('Agreement accepted.')
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <p>
        Status: {{
          active: agreement
            ? agreement.accepted
              ? 'Published'
              : 'Not published — agreement required'
            : 'Checking publication status...',
          hidden: 'Not published',
          deleted: 'Deleted',
        }[status] ?? 'Not published'}
      </p>

      <fieldset>
        <legend>Supervisor Participation Agreement</legend>

      {status !== 'deleted' && agreement && (
        <>
          {!agreement.accepted && (
            <details>
              <summary>
                Participation Agreement and Public Listing Consent
              </summary>
              <div className="agreement-markdown" style={{
                maxHeight: '400px',
                overflowY: 'auto',
                padding: '1rem',
                border: '1px solid #ccc',
              }}>
                <ReactMarkdown>{agreement.text}</ReactMarkdown>
                <hr />
                <div style={{
                  display: 'grid',
                  gap: '0.75rem',
                  margin: '1rem 0',
                }}>
                  <label className="agreement-checkbox">
                    <input
                      type="checkbox"
                      checked={accepted}
                      disabled={disabled || busy}
                      onChange={e => setAccepted(e.target.checked)}
                    />
                    {' '}I have read and agree to the Supervisor
                    Participation Agreement.
                  </label>

                  <label className="agreement-checkbox">
                    <input
                      type="checkbox"
                      checked={consent}
                      disabled={disabled || busy}
                      onChange={e => setConsent(e.target.checked)}
                    />
                    {' '}I authorize publication of my public
                    supervisor profile under the Public Listing Consent.
                  </label>
                </div>
                <button
                  type="button"
                  className="profile-save unsaved"
                  disabled={disabled || busy || !canPublish || !accepted || !consent}
                  onClick={saveAgreement}
                >
                  {busy ? 'Saving...' : 'Accept Agreement'}
                </button>
              </div>
            </details>
          )}

          {agreement.history?.map(saved => (
            <details key={saved.sha256}>
              <summary>
                Accepted Agreement — {saved.accepted_at} UTC
              </summary>
              <div className="agreement-markdown" style={{
                maxHeight: '400px',
                overflowY: 'auto',
                padding: '1rem',
                border: '1px solid #ccc',
              }}>
                <ReactMarkdown>{saved.text}</ReactMarkdown>
              </div>
            </details>
          ))}

          {agreement.accepted && (
            <p>Agreement and publication consent accepted.</p>
          )}
        </>
      )}



      {message && <p role="status">{message}</p>}
      {error && <p role="alert">{error}</p>}
      </fieldset>
    </>
  )
}
