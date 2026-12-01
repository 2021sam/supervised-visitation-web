import { useEffect, useState } from 'react'

import {
  fetchVerificationRequirements,
} from '../api/administration'

import type {
  ReviewDetails,
  VerificationRequirements,
} from '../api/administration'

import IdentityReview from './IdentityReview'
import CourtDirectoryReview from './CourtDirectoryReview'
import ApplicationDecision from './ApplicationDecision'
import QualificationReview from './QualificationReview'
import './VerificationChecklist.css'

interface Props {
  details: ReviewDetails
  onReviewed: () => Promise<void>
}

export default function VerificationChecklist({
  details,
  onReviewed,
}: Props) {
  const [requirements, setRequirements] =
    useState<VerificationRequirements | null>(null)

  const [error, setError] = useState('')

  const verificationId = details.application.verification_id

  useEffect(() => {
    let active = true

    fetchVerificationRequirements(verificationId)
      .then((result) => {
        if (active) setRequirements(result)
      })
      .catch((err: Error) => {
        if (active) setError(err.message)
      })

    return () => { active = false }
  }, [verificationId])

  if (error) return <p role="alert">{error}</p>

  if (!requirements) {
    return <p>Loading verification requirements...</p>
  }

  return (
    <>
      {!requirements.policy_configured && (
        <p role="alert">
          Professional qualification policy has not been
          configured for this state. Approval is unavailable.
        </p>
      )}

      {requirements.identity_required && (
        <IdentityReview
          details={details}
          onReviewed={onReviewed}
        />
      )}

      <fieldset>
        <legend>Professional Qualifications</legend>

        {requirements.qualification_requirements?.map(
          (qualificationType) => (
            <QualificationReview
              key={qualificationType}
              details={details}
              qualificationType={qualificationType}
              onReviewed={onReviewed}
            />
          ),
        )}

        {!requirements.policy_configured && (
          <p>No state-specific qualification policy available.</p>
        )}
      </fieldset>

      {requirements.court_evidence_required && (
        <CourtDirectoryReview
          details={details}
          onReviewed={onReviewed}
        />
      )}

      <ApplicationDecision
        details={details}
        requirements={requirements}
        onReviewed={onReviewed}
      />
    </>
  )
}
