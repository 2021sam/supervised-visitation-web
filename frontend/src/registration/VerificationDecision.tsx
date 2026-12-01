import type {
  VerificationApplication,
} from '../api/verification'

interface Props {
  application: VerificationApplication | null
}

export default function VerificationDecision({
  application,
}: Props) {
  if (!application) return null

  const status = application.status

  if (status === 'approved') {
    return (
      <fieldset>
        <legend>Professional Verification Approved</legend>
        <p role="status">
          Congratulations! Your professional verification
          application has been approved.
        </p>
        <p>
          Approval does not automatically publish your listing.
        </p>
      </fieldset>
    )
  }

  if (
    status !== 'additional_information_required' &&
    status !== 'rejected'
  ) return null

  return (
    <fieldset>
      <legend>
        {status === 'rejected'
          ? 'Professional Verification Update'
          : 'Additional Information Required'}
      </legend>

      <p role="status">
        {status === 'rejected'
          ? 'Your application was not approved.'
          : 'Additional information is required to complete your review.'}
      </p>

      {application.decision_message && (
        <>
          <strong>Message from our review team:</strong>
          <p style={{ whiteSpace: 'pre-wrap' }}>
            {application.decision_message}
          </p>
        </>
      )}

      {status === 'additional_information_required' && (
        <p>
          Address the requested information, save your changes,
          and resubmit your application for professional verification.
        </p>
      )}
    </fieldset>
  )
}
