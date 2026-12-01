import { useEffect, useState } from 'react'
import { fetchApplications } from '../api/administration'
import type {
  ApplicationStatusFilter,
  ReviewApplication,
} from '../api/administration'

interface Props {
  onSelect: (verificationId: number) => void
}

const STATUSES: {
  value: ApplicationStatusFilter
  label: string
}[] = [
  { value: 'all', label: 'All statuses' },
  { value: 'pending', label: 'Pending review' },
  { value: 'approved', label: 'Approved' },
  {
    value: 'additional_information_required',
    label: 'Additional information required',
  },
  { value: 'rejected', label: 'Rejected' },
  { value: 'revoked', label: 'Revoked' },
  { value: 'draft', label: 'Draft' },
]

export default function ApplicationQueue({ onSelect }: Props) {
  const [status, setStatus] =
    useState<ApplicationStatusFilter>('all')

  const [applications, setApplications] =
    useState<ReviewApplication[]>([])

  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)

  useEffect(() => {
    let active = true

    fetchApplications(status)
      .then((result) => {
        if (active) setApplications(result.applications)
      })
      .catch((err: Error) => {
        if (active) setError(err.message)
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => { active = false }
  }, [status, revision])

  function refresh() {
    setLoading(true)
    setError('')
    setApplications([])
    setRevision((value) => value + 1)
  }

  function changeStatus(value: ApplicationStatusFilter) {
    if (value === status) return

    setLoading(true)
    setError('')
    setApplications([])
    setStatus(value)
  }

  return (
    <section className="admin-application-queue">
      <h2>Professional Verification Applications</h2>

      <label htmlFor="admin-application-status">
        Application status
      </label>

      <select
        id="admin-application-status"
        value={status}
        onChange={(event) =>
          changeStatus(event.target.value as ApplicationStatusFilter)
        }
      >
        {STATUSES.map((item) => (
          <option key={item.value} value={item.value}>
            {item.label}
          </option>
        ))}
      </select>

      <button onClick={refresh} disabled={loading}>
        Refresh
      </button>

      {loading ? (
        <p>Loading applications...</p>
      ) : error ? (
        <p role="alert">{error}</p>
      ) : applications.length === 0 ? (
        <p>No applications in this queue.</p>
      ) : (
        <>
          <p>{applications.length} application(s)</p>

          <div className="admin-table-scroll">
            <table>
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Provider</th>
                  <th>Status</th>
                  <th>Email</th>
                  <th>County</th>
                  <th>State</th>
                  <th>Court Listed</th>
                  <th>Documents</th>
                  <th>Accepted</th>
                  <th>Submitted (UTC)</th>
                  <th>Action</th>
                </tr>
              </thead>

              <tbody>
                {applications.map((application) => (
                  <tr key={application.verification_id}>
                    <td>{application.verification_id}</td>
                    <td>
                      {application.business_name ||
                        [
                          application.first_name,
                          application.last_name,
                        ].filter(Boolean).join(' ') ||
                        'Not provided'}
                    </td>
                    <td>
                      {STATUSES.find(
                        item => item.value === application.status
                      )?.label ?? application.status}
                    </td>
                    <td>{application.account_email}</td>
                    <td>{application.county || '—'}</td>
                    <td>{application.state_code}</td>
                    <td>{application.court_listed}</td>
                    <td>{application.document_count}</td>
                    <td>{application.accepted_document_count}</td>
                    <td>{application.submitted_at || '—'}</td>
                    <td>
                      <button
                        onClick={() =>
                          onSelect(application.verification_id)
                        }
                      >
                        Review
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  )
}
