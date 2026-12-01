import { useState } from 'react'

import {
  credentialUrl,
  reviewCredential,
} from '../api/administration'

import type {
  ReviewDocument,
} from '../api/administration'

import './CredentialActions.css'

interface Props {
  verificationId: number
  document: ReviewDocument
  submissionRevision: number
  canReview: boolean
  onReviewed: () => Promise<void>
}

export default function CredentialActions({
  verificationId,
  document,
  submissionRevision,
  canReview,
  onReviewed,
}: Props) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [rejecting, setRejecting] = useState(false)
  const [reason, setReason] = useState('')

  async function decide(
    decision: 'accepted' | 'rejected',
  ) {
    if (busy || !canReview) return

    if (decision === 'rejected' && !reason.trim()) {
      setError('Enter a rejection reason.')
      return
    }

    setBusy(true)
    setError('')

    try {
      await reviewCredential(
        verificationId,
        document,
        submissionRevision,
        decision,
        decision === 'rejected' ? reason.trim() : null,
      )

      setRejecting(false)
      setReason('')

      await onReviewed()
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Unable to complete credential review.',
      )
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="credential-actions">
      <div className="credential-action-buttons">
        <a
          className="credential-view"
          href={credentialUrl(
            verificationId,
            document.document_id,
          )}
          target="_blank"
          rel="noopener noreferrer"
        >
          View
        </a>

        {canReview && (
          <>
            <button
              className="credential-accept"
              disabled={busy || document.status === 'accepted'}
              onClick={() => {
                if (window.confirm(
                  'Accept this credential?',
                )) {
                  void decide('accepted')
                }
              }}
            >
              Accept
            </button>

            <button
              className="credential-reject"
              disabled={busy || document.status === 'rejected'}
              onClick={() => setRejecting(!rejecting)}
            >
              Reject
            </button>
          </>
        )}
      </div>

      {rejecting && canReview && (
        <div className="credential-rejection">
          <textarea
            aria-label="Rejection reason"
            placeholder="Reason for rejecting this credential"
            value={reason}
            maxLength={4000}
            disabled={busy}
            onChange={(event) => setReason(event.target.value)}
          />

          <button
            className="credential-reject"
            disabled={busy || !reason.trim()}
            onClick={() => void decide('rejected')}
          >
            Confirm rejection
          </button>

          <button
            disabled={busy}
            onClick={() => setRejecting(false)}
          >
            Cancel
          </button>
        </div>
      )}

      {busy && <small>Saving...</small>}

      {error && (
        <small role="alert" className="credential-error">
          {error}
        </small>
      )}

      {document.review_notes && (
        <small>{document.review_notes}</small>
      )}
    </div>
  )
}
