import type { InquiryAllowance } from '../api/inquiry'
import './InquiryAllowance.css'

interface Props {
  allowance: InquiryAllowance
}

export default function InquiryAllowance({
  allowance: a,
}: Props) {
  return (
    <section className="inquiry-allowance">
      <h3>Your Inquiry Allowance</h3>

      <div className="inquiry-allowance-grid">
        <div>
          <span>Last 24 hours</span>
          <strong>{a.daily_used} / {a.daily_limit}</strong>
          <progress
            value={a.daily_used}
            max={a.daily_limit}
          />
          <span>{a.daily_remaining} remaining</span>
        </div>

        <div>
          <span>Last 365 days</span>
          <strong>{a.annual_used} / {a.annual_limit}</strong>
          <progress
            value={a.annual_used}
            max={a.annual_limit}
          />
          <span>{a.annual_remaining} remaining</span>
        </div>
      </div>

      <p>Total submissions: {a.total_submissions}</p>

      <p>
        <strong>
          Available submissions: {a.remaining}
        </strong>
      </p>

      {a.remaining === 0 && (
        <p className="inquiry-limit-warning" role="status">
          Submission limit reached.
          {a.next_available_at && (
            <>
              {' '}Next available:{' '}
              {new Date(
                a.next_available_at
              ).toLocaleString()}.
            </>
          )}
        </p>
      )}

      <small>
        Retrying an unsuccessful email does not
        consume another submission.
      </small>
    </section>
  )
}
