import { useState } from 'react'

import {
  fetchCourtCandidates,
  saveCourtEvidence,
} from '../api/administration'

import type {
  CourtCandidate,
  ReviewDetails,
} from '../api/administration'

interface Props {
  details: ReviewDetails
  onReviewed: () => Promise<void>
}

function safeHttpsUrl(value: string) {
  try {
    const url = new URL(value)

    if (
      url.protocol !== 'https:' ||
      url.username ||
      url.password ||
      url.port ||
      url.hash
    ) return null

    return url.href
  } catch {
    return null
  }
}

export default function CourtDirectoryReview({
  details,
  onReviewed,
}: Props) {
  const application = details.application

  const [candidates, setCandidates] =
    useState<CourtCandidate[] | null>(null)

  const [editing, setEditing] = useState(false)
  const [searching, setSearching] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [searchError, setSearchError] = useState('')
  const [confirmed, setConfirmed] = useState(false)

  const [fields, setFields] = useState({
    court_name: '',
    county: '',
    source_url: application.court_directory_url || '',
    authorized_host: '',
    listed_name: '',
    listed_phone: '',
    listed_email: '',
    review_notes: '',
  })

  const canReview = application.status === 'pending'

  const latest = details.court_evidence.at(-1)

  const current =
    latest?.submission_revision ===
    application.submission_revision

  function updateField(
    field: keyof typeof fields,
    value: string,
  ) {
    setFields((previous) => ({
      ...previous,
      [field]: value,
    }))

    setConfirmed(false)
  }

  async function findMatches() {
    setSearching(true)
    setSearchError('')

    try {
      const result = await fetchCourtCandidates(
        application.verification_id,
      )

      setCandidates(result.candidates)
    } catch (err) {
      setSearchError(
        err instanceof Error
          ? err.message
          : 'Unable to search acquisition registry.',
      )
    } finally {
      setSearching(false)
    }
  }

  function selectCandidate(candidate: CourtCandidate) {
    setFields({
      court_name: '',
      county: candidate.county || '',
      source_url: candidate.source_url || '',
      authorized_host: '',
      listed_name: candidate.name || '',
      listed_phone: candidate.phone || '',
      listed_email: candidate.email || '',
      review_notes: '',
    })

    setConfirmed(false)
    setError('')
    setEditing(true)
  }

  const submittedLink = safeHttpsUrl(
    application.court_directory_url || '',
  )

  const sourceLink = safeHttpsUrl(fields.source_url)

  const ready =
    confirmed &&
    Boolean(sourceLink) &&
    Boolean(fields.court_name.trim()) &&
    Boolean(fields.authorized_host.trim()) &&
    Boolean(fields.listed_name.trim()) &&
    Boolean(
      fields.listed_phone.trim() ||
      fields.listed_email.trim()
    ) &&
    Boolean(fields.review_notes.trim())

  async function save() {
    if (!canReview || busy || !ready) return

    setBusy(true)
    setError('')

    try {
      await saveCourtEvidence(
        application.verification_id,
        {
          expected_submission_revision:
            application.submission_revision,
          state_code: application.state_code,
          court_name: fields.court_name.trim(),
          county: fields.county.trim() || null,
          source_url: fields.source_url.trim(),
          authorized_host: fields.authorized_host.trim(),
          listed_name: fields.listed_name.trim(),
          listed_phone: fields.listed_phone.trim() || null,
          listed_email: fields.listed_email.trim() || null,
          review_notes: fields.review_notes.trim(),
        },
      )

      await onReviewed()

      setEditing(false)
      setConfirmed(false)
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Unable to save court evidence.',
      )
    } finally {
      setBusy(false)
    }
  }

  return (
    <fieldset>
      <legend>Official Court Directory</legend>

      <p>
        Status: <strong>
          {current ? 'Evidence recorded' : 'Pending'}
        </strong>
      </p>

      {submittedLink && (
        <p>
          <a
            href={submittedLink}
            target="_blank"
            rel="noopener noreferrer"
            className="credential-view"
          >
            View Submitted Court Directory
          </a>
        </p>
      )}

      {current && (
        <>
          <p>Court: {String(latest?.court_name || '')}</p>
          <p>
            Listed provider: {String(latest?.listed_name || '')}
          </p>
          <p>Source: {String(latest?.source_url || '')}</p>
        </>
      )}

      {canReview && (
        <>
          <div className="credential-action-buttons">
            <button
              disabled={searching || busy}
              onClick={() => void findMatches()}
            >
              {searching
                ? 'Searching...'
                : 'Find Existing Matches'}
            </button>

            <button
              disabled={busy}
              onClick={() => {
                setConfirmed(false)
                setEditing(true)
              }}
            >
              Manual Court Review
            </button>
          </div>

          {searchError && (
            <p role="alert">{searchError}</p>
          )}

          {candidates !== null && (
            <div className="admin-court-candidates">
              <p>
                {candidates.length} potential matches found.
              </p>

              {candidates.length === 0 && (
                <p>
                  No existing match. Review the official
                  court directory manually.
                </p>
              )}

              {candidates.map((candidate) => {
                const courtLink = safeHttpsUrl(
                  candidate.court_url,
                )

                const directoryLink = safeHttpsUrl(
                  candidate.source_url,
                )

                return (
                  <div
                    key={candidate.supervisor_id}
                    className="admin-court-candidate"
                  >
                    <strong>{candidate.name}</strong>

                    <p>{candidate.county}, {candidate.state_code}</p>
                    <p>Phone: {candidate.phone || 'Not listed'}</p>
                    <p>Email: {candidate.email || 'Not listed'}</p>

                    <p>
                      Match: {candidate.matching_evidence
                        .map((value) => value.replaceAll('_', ' '))
                        .join(', ')}
                    </p>

                    <div className="credential-action-buttons">
                      {courtLink && (
                        <a
                          href={courtLink}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="credential-view"
                        >
                          Court Website
                        </a>
                      )}

                      {directoryLink && (
                        <a
                          href={directoryLink}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="credential-view"
                        >
                          View Directory
                        </a>
                      )}

                      <button
                        disabled={busy}
                        onClick={() => selectCandidate(candidate)}
                      >
                        Use Candidate
                      </button>
                    </div>
                  </div>
                )
              })}
            </div>
          )}

          {editing && (
            <div className="admin-verification-form">
              <strong>Manual Court Confirmation</strong>

              <p>
                Independently confirm that the source
                belongs to the official court and that
                the provider is currently listed.
              </p>

              {([
                ['court_name', 'Official court name'],
                ['county', 'County'],
                ['source_url', 'Official directory URL'],
                ['authorized_host', 'Confirmed official hostname'],
                ['listed_name', 'Listed provider name'],
                ['listed_phone', 'Listed phone'],
                ['listed_email', 'Listed email'],
              ] as const).map(([field, label]) => (
                <label key={field}>
                  {label}
                  <input
                    value={fields[field]}
                    disabled={busy}
                    onChange={(event) =>
                      updateField(field, event.target.value)
                    }
                  />
                </label>
              ))}

              {sourceLink && (
                <a
                  href={sourceLink}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="credential-view"
                >
                  Open Directory Source
                </a>
              )}

              <label>
                Review notes
                <textarea
                  value={fields.review_notes}
                  maxLength={4000}
                  disabled={busy}
                  onChange={(event) =>
                    updateField(
                      'review_notes',
                      event.target.value,
                    )
                  }
                />
              </label>

              <label className="admin-court-confirmation">
                <input
                  type="checkbox"
                  checked={confirmed}
                  disabled={busy}
                  onChange={(event) =>
                    setConfirmed(event.target.checked)
                  }
                />
                I independently confirmed the official
                court source and current provider listing.
              </label>

              <div className="credential-action-buttons">
                <button
                  className="credential-accept"
                  disabled={busy || !ready}
                  onClick={() => void save()}
                >
                  {busy ? 'Saving...' : 'Confirm Court Listing'}
                </button>

                <button
                  disabled={busy}
                  onClick={() => {
                    setEditing(false)
                    setConfirmed(false)
                  }}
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
