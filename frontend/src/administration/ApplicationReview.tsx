import ReactMarkdown from 'react-markdown'
import { useEffect, useState } from 'react'
import CredentialActions from './CredentialActions'
import VerificationChecklist from './VerificationChecklist'
import { fetchApplicationDetails } from '../api/administration'
import type { ReviewDetails } from '../api/administration'

interface Props {
  verificationId: number
  onBack: () => void
}

function display(value: unknown): string {
  return value === null || value === undefined || value === ''
    ? '—'
    : String(value)
}

export default function ApplicationReview({
  verificationId,
  onBack,
}: Props) {
  const [details, setDetails] = useState<ReviewDetails | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true

    fetchApplicationDetails(verificationId)
      .then((result) => {
        if (active) setDetails(result)
      })
      .catch((err: Error) => {
        if (active) setError(err.message)
      })

    return () => { active = false }
  }, [verificationId])

  async function refreshDetails() {
    const result = await fetchApplicationDetails(verificationId)
    setDetails(result)
  }

  const profile = details?.profile

  return (
    <section className="admin-application-review">
      <button onClick={onBack}>
        Back to Applications
      </button>

      <h2>Application #{verificationId}</h2>

      {error ? (
        <p role="alert">{error}</p>
      ) : !details ? (
        <p>Loading application...</p>
      ) : (
        <>
          <fieldset>
            <legend>Professional Verification</legend>

            <p>Status: <strong>{details.application.status}</strong></p>
            <p>State: {details.application.state_code}</p>
            <p>Court listed: {details.application.court_listed}</p>
            <p>Submitted: {display(details.application.submitted_at)}</p>
            <p>
              Court directory URL:{' '}
              {display(details.application.court_directory_url)}
            </p>
          </fieldset>

          <fieldset>
            <legend>Provider Information</legend>

            <p>
              Name: {[
                profile?.first_name,
                profile?.middle_name,
                profile?.last_name,
              ].filter(Boolean).join(' ') || '—'}
            </p>

            <p>Business: {display(profile?.business_name)}</p>
            <p>Type: {display(profile?.provider_type)}</p>
            <p>Account: {details.application.account_email}</p>
            <p>Phone: {display(profile?.phone)}</p>
            <p>Email: {display(profile?.email)}</p>
            <p>County: {display(profile?.county)}</p>
            <p>City: {display(profile?.city)}</p>
            <p>ZIP code: {display(profile?.zip_code)}</p>
          </fieldset>

          <fieldset>
            <legend>Accepted Agreements</legend>

            {!details.agreements?.length ? (
              <p>No agreement accepted yet.</p>
            ) : (
              details.agreements.map(agreement => (
                <details key={agreement.sha256}>
                  <summary>
                    Accepted Agreement — {agreement.accepted_at} UTC
                  </summary>
                  <p>
                    Publication consent: {
                      agreement.publication_consent === 1
                        ? 'Accepted'
                        : 'Not accepted'
                    }
                  </p>
                  <div className="agreement-markdown" style={{
                    maxHeight: '400px',
                    overflowY: 'auto',
                    padding: '1rem',
                    border: '1px solid #ccc',
                  }}>
                    <ReactMarkdown>
                      {agreement.text}
                    </ReactMarkdown>
                  </div>
                </details>
              ))
            )}
          </fieldset>

          <fieldset>
            <legend>Uploaded Credentials</legend>

            {details.documents.length === 0 ? (
              <p>No credentials uploaded.</p>
            ) : (
              <div className="admin-table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Credential</th>
                      <th>Status</th>
                      <th>Size</th>
                      <th>Uploaded (UTC)</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {details.documents.map((document) => (
                      <tr key={document.document_id}>
                        <td>
                          {document.document_type.replaceAll('_', ' ')}
                        </td>
                        <td>{document.status}</td>
                        <td>
                          {Math.ceil(document.size_bytes / 1024)} KB
                        </td>
                        <td>{document.uploaded_at}</td>
                        <td>
                          <CredentialActions
                            key={`${document.document_id}:${document.sha256}:${details.application.submission_revision}`}
                            verificationId={verificationId}
                            document={document}
                            submissionRevision={
                              details.application.submission_revision
                            }
                            canReview={
                              ['pending', 'approved', 'revoked'].includes(
                                details.application.status
                              )
                            }
                            onReviewed={refreshDetails}
                          />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </fieldset>

          <VerificationChecklist
            key={`${verificationId}:${details.application.submission_revision}`}
            details={details}
            onReviewed={refreshDetails}
          />

          <fieldset>
            <legend>Verification Progress</legend>

            <p>
              Identity: {display(details.latest_identity_check?.status)}
            </p>
            <p>
              Court evidence: {details.court_evidence.length}
            </p>
            <p>
              Qualification checks: {details.qualification_checks.length}
            </p>
            <p>
              Review events: {details.review_events.length}
            </p>
          </fieldset>
        </>
      )}
    </section>
  )
}
