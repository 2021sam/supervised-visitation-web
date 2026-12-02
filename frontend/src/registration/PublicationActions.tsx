import './Agreement.css'
import ReactMarkdown from 'react-markdown'
import { useEffect, useState } from 'react'
import { changePublication } from '../api/registration'
import type { PublicationAction } from '../api/registration'
import {
  fetchAgreement,
  acceptAgreement,
} from '../api/agreements'
import type { ProviderAgreement } from '../api/agreements'

interface Props {
  status: string
  disabled: boolean
  onChange: (status: string) => void
}

export default function PublicationActions({
  status,
  disabled,
  onChange,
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
        if (active) setAgreement(data)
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

  async function run(action: PublicationAction) {
    if (
      action === 'delete' &&
      !window.confirm('Permanently remove your directory listing?')
    ) return

    setBusy(true)
    setMessage('')
    setError('')

    try {
      if (action === 'publish') {
        if (!agreement || !canPublish) {
          throw new Error('Both acceptances are required.')
        }

        if (!agreement.accepted) {
          await acceptAgreement(agreement)
          setAgreement(await fetchAgreement())
        }
      }

      const result = await changePublication(action)

      onChange(String(result.profile?.status ?? status))

      setMessage({
        publish: 'Your profile has been published.',
        publish_with_contact: 'Your profile has been published with contact information.',
        hide: 'Your profile has been unpublished.',
        delete: 'Your directory listing has been deleted.',
      }[action])
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <fieldset>
      <legend>Supervisor Participation Agreement</legend>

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

          {agreement.accepted ? (
            <p>Agreement and publication consent accepted.</p>
          ) : (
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
          )}
        </>
      )}

      {status !== 'deleted' && (
        <div style={{
          display: 'flex',
          flexWrap: 'wrap',
          gap: '0.75rem',
        }}>
          {(status !== 'active' || (agreement && !agreement.accepted)) && (
            <button
              type="button"
              disabled={disabled || busy || !canPublish}
              onClick={() => run('publish')}
            >
              Publish Profile
            </button>
          )}

          {status === 'active' && (
            <button
              type="button"
              disabled={disabled || busy}
              onClick={() => run('hide')}
            >
              Unpublish Profile
            </button>
          )}

          <button
            type="button"
            disabled={disabled || busy}
            onClick={() => run('delete')}
          >
            Delete Profile
          </button>
        </div>
      )}

      {message && <p role="status">{message}</p>}
      {error && <p role="alert">{error}</p>}
    </fieldset>
  )
}
