import { useState } from 'react'
import { saveVerificationCheck } from '../api/administration'
import type { ReviewDetails } from '../api/administration'

interface Props {
  details: ReviewDetails
  onReviewed: () => Promise<void>
}

export default function IdentityReview({
  details,
  onReviewed,
}: Props) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const application = details.application
  const latest = details.latest_identity_check
  const current =
    latest?.submission_revision === application.submission_revision

  const firstName = String(details.profile?.first_name ?? '').trim()
  const middleName = String(details.profile?.middle_name ?? '').trim()
  const lastName = String(details.profile?.last_name ?? '').trim()

  const name = [firstName, middleName, lastName]
    .filter(Boolean)
    .join(' ')

  const canReview = application.status === 'pending'

  async function save(status: 'verified' | 'failed') {
    if (busy || !canReview) return

    if (status === 'verified' && (!firstName || !lastName)) {
      setError('Applicant name is incomplete.')
      return
    }

    setBusy(true)
    setError('')

    try {
      await saveVerificationCheck(
        application.verification_id,
        'identity',
        {
          expected_submission_revision:
            application.submission_revision,
          status,
          review_notes: status === 'verified'
            ? 'Administrator confirmed identity after live video ID review.'
            : 'Administrator rejected identity verification.',
          verified_first_name:
            status === 'verified' ? firstName : null,
          verified_middle_name:
            status === 'verified' ? middleName || null : null,
          verified_last_name:
            status === 'verified' ? lastName : null,
        },
      )

      await onReviewed()
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Unable to save identity decision.',
      )
    } finally {
      setBusy(false)
    }
  }

  return (
    <fieldset>
      <legend>Identity Verification</legend>

      <p>Applicant: <strong>{name}</strong></p>

      <p>
        Status: <strong>
          {current ? String(latest?.status) : 'Pending'}
        </strong>
      </p>

      {canReview && (
        <>
          <p>
            Verify only after completing a live video
            government-issued photo ID check.
          </p>

          <div className="credential-action-buttons">
            <button
              className="credential-accept"
              disabled={
                busy ||
                !firstName ||
                !lastName ||
                (current && latest?.status === 'verified')
              }
              onClick={() => void save('verified')}
            >
              Verify Identity
            </button>

            <button
              className="credential-reject"
              disabled={
                busy ||
                (current && latest?.status === 'failed')
              }
              onClick={() => void save('failed')}
            >
              Reject Identity
            </button>
          </div>
        </>
      )}

      {error && <p role="alert">{error}</p>}
    </fieldset>
  )
}
