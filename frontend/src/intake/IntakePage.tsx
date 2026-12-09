import { useEffect, useState } from 'react'
import { fetchSession } from '../api/auth'
import { fetchIntake, authorizeIntake, saveIntake, submitIntake } from '../api/intake'
import type { IntakeData } from '../api/intake'
import AuthPanel from '../auth/AuthPanel'
import InquiryFields from '../inquiry/InquiryFields'
import '../inquiry/InquiryForm.css'

export default function IntakePage() {
  const submissionId = Number(
    new URLSearchParams(window.location.search)
      .get('submission_id')
  )

  const [data, setData] = useState<IntakeData | null>(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [dirty, setDirty] = useState(false)
  const [saveStatus, setSaveStatus] = useState('')

  useEffect(() => {
    let active = true

    async function load() {
      try {
        if (!Number.isSafeInteger(submissionId) ||
            submissionId <= 0) {
          throw new Error('Invalid Intake link.')
        }

        const session = await fetchSession()

        if (session.authenticated) {
          const result = await fetchIntake(submissionId)
          if (active) setData(result)
        }
      } catch (err) {
        if (active) setError((err as Error).message)
      } finally {
        if (active) setLoading(false)
      }
    }

    void load()
    return () => { active = false }
  }, [submissionId])

  async function handleSave() {
    if (!data || data.role !== 'client' || busy || !dirty) return

    setBusy(true)
    setError('')
    setSaveStatus('Saving...')

    try {
      setData(await saveIntake(submissionId, data.form_data))
      setDirty(false)
      setSaveStatus('Saved')
    } catch (err) {
      setError((err as Error).message)
      setSaveStatus('Save failed')
    } finally {
      setBusy(false)
    }
  }

  async function handleSubmit() {
    if (!data || data.role !== 'client' || busy) return

    if (!data.submitted && (
      data.form_data.reporting_ack !== 'Yes' ||
      data.form_data.intake_consent !== 'Yes'
    )) return

    setBusy(true)
    setError('')

    try {
      setData(await submitIntake(
        submissionId,
        data.form_data,
      ))
      setDirty(false)
      setSaveStatus('')
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  async function handleAuthorize() {
    if (busy) return

    setBusy(true)
    setError('')

    try {
      await authorizeIntake(submissionId)
      setData(await fetchIntake(submissionId))
    } catch (err) {
      setError((err as Error).message)
      try {
        setData(await fetchIntake(submissionId))
      } catch {
        // Preserve the original error.
      }
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <nav className="inquiry-navigation">
        <a href="/">Return to Directory</a>
      </nav>

      <main className="inquiry-form">
        <h1>Visitation Intake</h1>

        {loading ? (
          <p role="status">Loading Intake...</p>
        ) : data ? (
          <>
            <h2>
              {data.submitted
                ? 'Submitted Intake'
                : data.role === 'supervisor'
                  ? 'Review Visitation Inquiry'
                  : 'Your Intake Information'}
            </h2>

            <p>
              <strong>Client email:</strong> {data.client_email}
              {' (Verified)'}
            </p>

            <InquiryFields
              fields={data.fields}
              yesNoUnknownFields={data.yes_no_unknown_fields}
              checkboxFields={data.checkbox_fields}
              values={data.form_data}
              disabled={busy || data.submitted || data.role !== 'client'}
              onChange={(field, value) => {
                setData(previous => previous ? {
                  ...previous,
                  form_data: {
                    ...previous.form_data,
                    [field]: value,
                  },
                } : null)
                setDirty(true)
                setSaveStatus('Unsaved changes')
              }}
            />

            {data.submitted ? (
              <>
                <p role="status">Intake submitted.</p>
                <p>Submitted (UTC): {data.submitted_at}</p>

                {data.role === 'client' && (
                  data.submission_email_sent ? (
                    <p>Supervisor notified by email.</p>
                  ) : (
                    <>
                      <p>
                        Intake saved. Email notification
                        has not been completed.
                      </p>
                      <button
                        type="button"
                        className="inquiry-submit"
                        disabled={busy}
                        onClick={handleSubmit}
                      >
                        {busy ? 'Please wait...' : 'Retry Email'}
                      </button>
                    </>
                  )
                )}
              </>
            ) : data.role === 'supervisor' ? (
              <>
                <p>
                  Intake authorization does not constitute
                  acceptance of the case.
                </p>

                {data.authorized && (
                  <p role="status">Intake authorized.</p>
                )}

                {data.email_sent ? (
                  <p role="status">
                    Intake invitation emailed to client.
                  </p>
                ) : (
                  <button
                    type="button"
                    className="inquiry-submit"
                    disabled={busy}
                    onClick={handleAuthorize}
                  >
                    {busy
                      ? 'Please wait...'
                      : data.authorized
                        ? 'Retry Email'
                        : 'Authorize Intake'}
                  </button>
                )}
              </>
            ) : (
              <>
                <button
                  type="button"
                  className="inquiry-submit"
                  disabled={busy || !dirty}
                  onClick={handleSave}
                >
                  {busy ? 'Saving...' : 'Save Intake'}
                </button>

                <p role="status">{saveStatus}</p>

                <p>
                  Review your information before submitting.
                  Submitted Intake information cannot be edited.
                </p>

                <button
                  type="button"
                  className="inquiry-submit"
                  disabled={
                    busy ||
                    data.form_data.reporting_ack !== 'Yes' ||
                    data.form_data.intake_consent !== 'Yes'
                  }
                  onClick={handleSubmit}
                >
                  {busy ? 'Please wait...' : 'Submit Intake'}
                </button>
              </>
            )}
          </>
        ) : !error ? (
          <>
            <p>Verify your email to continue.</p>
            <AuthPanel submissionId={submissionId} />
          </>
        ) : null}

        {error && <p role="alert">{error}</p>}
      </main>
    </>
  )
}
