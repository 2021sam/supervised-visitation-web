import { useState } from 'react'
import { saveVerificationCheck } from '../api/administration'
import type { ReviewDetails } from '../api/administration'

interface Props {
  details: ReviewDetails
  qualificationType: string
  onReviewed: () => Promise<void>
}

export default function QualificationReview({
  details,
  qualificationType,
  onReviewed,
}: Props) {
  const [editing, setEditing] = useState(false)
  const [status, setStatus] = useState('confirmed')
  const [evidence, setEvidence] = useState('')
  const [notes, setNotes] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const application = details.application
  const latest =
    details.latest_qualification_checks[qualificationType]

  const current = latest?.submission_revision ===
    application.submission_revision

  const canReview = application.status === 'pending'

  async function save() {
    if (busy || !canReview || !notes.trim()) return

    if (status === 'confirmed' && !evidence.trim()) {
      setError('Enter the evidence supporting confirmation.')
      return
    }

    setBusy(true)
    setError('')

    try {
      await saveVerificationCheck(
        application.verification_id,
        'qualifications',
        {
          expected_submission_revision:
            application.submission_revision,
          qualification_type: qualificationType,
          status,
          review_notes: notes.trim(),
          evidence_reference: evidence.trim() || null,
          valid_until: null,
        },
      )

      await onReviewed()
      setEditing(false)
      setEvidence('')
      setNotes('')
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Unable to save qualification check.',
      )
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="admin-qualification">
      <div className="admin-qualification-heading">
        <strong className="admin-qualification-name">
          {qualificationType.replaceAll('_', ' ')}
        </strong>

        <span>
          {current ? String(latest?.status) : 'Pending'}
        </span>

        {canReview && !editing && (
          <button onClick={() => setEditing(true)}>
            Review
          </button>
        )}
      </div>

      {current && Boolean(latest?.evidence_reference) && (
        <p>Evidence: {String(latest?.evidence_reference)}</p>
      )}

      {current && Boolean(latest?.valid_until) && (
        <p>Expires: {String(latest?.valid_until)}</p>
      )}

      {canReview && editing && (
        <div className="admin-verification-form">
          <label>
            Decision
            <select
              value={status}
              disabled={busy}
              onChange={(e) => setStatus(e.target.value)}
            >
              <option value="confirmed">Confirmed</option>
              <option value="failed">Failed</option>
              <option value="inconclusive">Inconclusive</option>
            </select>
          </label>

          <label>
            Evidence reference
            <input
              value={evidence}
              maxLength={2000}
              disabled={busy}
              placeholder="Issuer, registry or supporting evidence"
              onChange={(e) => setEvidence(e.target.value)}
            />
          </label>


          <label>
            Review notes
            <textarea
              value={notes}
              maxLength={4000}
              disabled={busy}
              onChange={(e) => setNotes(e.target.value)}
            />
          </label>

          <div className="credential-action-buttons">
            <button
              className="credential-accept"
              disabled={
                busy ||
                !notes.trim() ||
                (status === 'confirmed' && !evidence.trim())
              }
              onClick={() => void save()}
            >
              {busy ? 'Saving...' : 'Save Decision'}
            </button>

            <button
              disabled={busy}
              onClick={() => setEditing(false)}
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      {error && <p role="alert">{error}</p>}
    </div>
  )
}
