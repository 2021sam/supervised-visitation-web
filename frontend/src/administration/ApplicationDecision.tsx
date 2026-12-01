import { useState } from 'react'

import {
  saveApplicationDecision,
} from '../api/administration'

import type {
  FinalApplicationDecision,
  ReviewDetails,
  VerificationRequirements,
} from '../api/administration'

interface Props {
  details: ReviewDetails
  requirements: VerificationRequirements
  onReviewed: () => Promise<void>
}

const DECISION_LABELS: Record<FinalApplicationDecision, string> = {
  approved: 'Approve Application',
  rejected: 'Reject Application',
  additional_information_required: 'Request Information',
}

export default function ApplicationDecision({
  details,
  requirements,
  onReviewed,
}: Props) {
  const [decision, setDecision] =
    useState<FinalApplicationDecision | null>(null)

  const [notes, setNotes] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const application = details.application

  const pending = application.status === 'pending'
  const reviewable = pending || application.status === 'revoked'

  const revision = application.submission_revision

  const identity = details.latest_identity_check

  const identityReady =
    identity?.status === 'verified' &&
    identity?.submission_revision === revision

  const qualificationsReady =
    requirements.qualification_requirements !== null &&
    requirements.qualification_requirements.every((type) => {
      const check = details.latest_qualification_checks[type]

      return (
        check?.status === 'confirmed' &&
        check?.submission_revision === revision
      )
    })

  const latestCourtEvidence =
    details.court_evidence.at(-1)

  const courtReady =
    !requirements.court_evidence_required ||
    latestCourtEvidence?.submission_revision === revision

  const documentsReady =
    requirements.verification_method !== 'credential_review' ||
    (
      details.documents.length > 0 &&
      details.documents.every(
        (document) => document.status === 'accepted',
      )
    )

  const approvalReady =
    requirements.policy_configured &&
    identityReady &&
    qualificationsReady &&
    courtReady &&
    documentsReady

  function selectDecision(value: FinalApplicationDecision) {
    setDecision(value)
    setNotes('')
    setError('')
  }

  async function save() {
    if (!decision || busy || !reviewable) return
    if (!pending && decision !== 'approved') return

    if (decision === 'approved' && !approvalReady) return

    if (decision !== 'approved' && !notes.trim()) return

    if (!window.confirm(
      `${DECISION_LABELS[decision]} #${application.verification_id}?`,
    )) return

    setBusy(true)
    setError('')

    try {
      await saveApplicationDecision(
        application.verification_id,
        revision,
        decision,
        requirements.verification_method,
        notes.trim() || null,
      )

      setDecision(null)
      setNotes('')

      await onReviewed()
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Unable to save application decision.',
      )
    } finally {
      setBusy(false)
    }
  }

  return (
    <fieldset>
      <legend>Application Decision</legend>

      <p>
        Status: <strong>
          {application.status.replaceAll('_', ' ')}
        </strong>
      </p>

      {reviewable && (
        <>
          <div className="admin-decision-checklist">
            <p>
              {requirements.policy_configured ? '✓' : '○'}
              {' '}State verification policy
            </p>

            <p>
              {identityReady ? '✓' : '○'}
              {' '}Identity verification
            </p>

            <p>
              {qualificationsReady ? '✓' : '○'}
              {' '}Professional qualifications
            </p>

            {requirements.court_evidence_required && (
              <p>
                {courtReady ? '✓' : '○'}
                {' '}Official court directory evidence
              </p>
            )}

            {requirements.verification_method ===
              'credential_review' && (
              <p>
                {documentsReady ? '✓' : '○'}
                {' '}Uploaded credentials
              </p>
            )}
          </div>

          <div className="credential-action-buttons">
            <button
              className="credential-accept"
              disabled={busy || !approvalReady}
              onClick={() => selectDecision('approved')}
            >
              Approve Application
            </button>

{pending && (
            <button
              disabled={busy}
              onClick={() => selectDecision(
                'additional_information_required',
              )}
            >
              Request Information
            </button>
            )}

{pending && (
            <button
              className="credential-reject"
              disabled={busy}
              onClick={() => selectDecision('rejected')}
            >
              Reject Application
            </button>
            )}
          </div>

          {!approvalReady && (
            <p>
              Complete the outstanding verification
              requirements before approving this application.
            </p>
          )}

          {decision && (
            <div className="admin-verification-form">
              <strong>{DECISION_LABELS[decision]}</strong>

              <label>
                {decision === 'approved'
                  ? 'Review notes (optional)'
                  : 'Message to provider (required)'}

                <textarea
                  value={notes}
                  maxLength={4000}
                  disabled={busy}
                  onChange={(e) => setNotes(e.target.value)}
                />
              </label>

              {decision !== 'approved' && (
                <p>
                  This message will be visible to the provider.
                  Do not include confidential internal review information.
                </p>
              )}

              {decision === 'approved' && (
                <p>
                  Approval does not automatically publish
                  this provider in the public directory.
                </p>
              )}

              <div className="credential-action-buttons">
                <button
                  disabled={
                    busy ||
                    (decision === 'approved' && !approvalReady) ||
                    (decision !== 'approved' && !notes.trim())
                  }
                  onClick={() => void save()}
                >
                  {busy ? 'Saving...' : 'Confirm Decision'}
                </button>

                <button
                  disabled={busy}
                  onClick={() => setDecision(null)}
                >
                  Cancel
                </button>
              </div>
            </div>
          )}
        </>
      )}

      {error && <p role="alert">{error}</p>}
    </fieldset>
  )
}
