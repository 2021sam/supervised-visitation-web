import { useEffect, useRef, useState } from 'react'
import {
  fetchInquiry,
  saveInquiry,
  submitInquiry,
  retryInquiry,
} from '../api/inquiry'
import type {
  InquiryData,
  InquiryValues,
} from '../api/inquiry'

import InquiryAllowance from './InquiryAllowance'
import InquiryPrivacyWarning from './InquiryPrivacyWarning'
import InquiryFields from './InquiryFields'
import InquiryConsent from './InquiryConsent'
import InquirySuccessAnimation from './InquirySuccessAnimation'
import './InquiryForm.css'

interface Props {
  data: InquiryData
  supervisorId: number
  supervisorName: string
}

export default function InquiryForm({
  data,
  supervisorId,
  supervisorName,
}: Props) {
  const [values, setValues] = useState<InquiryValues>(
    data.inquiry?.form_data || {}
  )
  const [allowance, setAllowance] = useState(data.allowance)
  const [consent, setConsent] = useState(false)
  const [busy, setBusy] = useState(false)
  const [saveStatus, setSaveStatus] = useState('')
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [retryId, setRetryId] = useState<number | null>(null)

  const saved = useRef(JSON.stringify(values))
  const queue = useRef<Promise<void>>(Promise.resolve())

  function persist(current: InquiryValues) {
    const snapshot = JSON.stringify(current)

    const operation = queue.current.then(async () => {
      if (saved.current === snapshot) return

      setSaveStatus('Saving...')
      await saveInquiry(current)
      saved.current = snapshot
      setSaveStatus('Saved automatically')
    })

    queue.current = operation.catch(() => {
      setSaveStatus('Automatic save failed')
    })

    return operation
  }

  useEffect(() => {
    if (busy || JSON.stringify(values) === saved.current) return

    const timer = window.setTimeout(() => {
      void persist(values).catch(() => {})
    }, 1000)

    return () => window.clearTimeout(timer)
  }, [values, busy])

  async function refreshAllowance() {
    const latest = await fetchInquiry()
    setAllowance(latest.allowance)
  }

  async function handleSubmit() {
    if (busy || !consent || allowance.remaining === 0) return

    setBusy(true)
    setError('')
    setMessage('')

    try {
      await persist(values)
      await saveInquiry(values)

      const result = await submitInquiry(
        supervisorId, consent, values
      )

      setConsent(false)
      setRetryId(result.email_sent ? null : result.submission_id)
      setMessage(
        result.email_sent
          ? 'Your inquiry was emailed to the Supervisor.'
          : 'Email could not be confirmed. Please retry.'
      )
    } catch (err) {
      setError((err as Error).message)
    } finally {
      await refreshAllowance().catch(() => {
        setError('Unable to refresh submission allowance.')
      })
      setBusy(false)
    }
  }

  async function handleRetry() {
    if (retryId === null || busy) return

    setBusy(true)
    setError('')

    try {
      const result = await retryInquiry(retryId)

      if (result.email_sent) {
        setRetryId(null)
        setMessage('Your inquiry was emailed to the Supervisor.')
      } else {
        setMessage('Email could not be confirmed. Please retry.')
      }
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="inquiry-form">
      <h1>Visitation Inquiry</h1>
      <h2>Supervisor: {supervisorName}</h2>

      <InquiryAllowance allowance={allowance} />
      <InquiryPrivacyWarning />

      <p>
        <strong>Verified email:</strong> {data.email}
      </p>

      <p>
        Your information is saved automatically
        and can be reused for future inquiries.
      </p>

      <InquiryFields
        fields={data.fields}
        values={values}
        disabled={busy}
        onChange={(field, value) => {
          setValues(previous => ({
            ...previous,
            [field]: value,
          }))
          setConsent(false)
          setSaveStatus('Unsaved changes')
        }}
      />

      <p role="status">{saveStatus}</p>

      <InquiryConsent
        checked={consent}
        disabled={busy}
        onChange={setConsent}
      />

      <button
        type="button"
        className="inquiry-submit"
        disabled={
          busy ||
          !consent ||
          allowance.remaining === 0 ||
          retryId !== null
        }
        onClick={handleSubmit}
      >
        {busy ? 'Please wait...' : 'Submit Inquiry'}
      </button>

      {message === 'Your inquiry was emailed to the Supervisor.' ? (
        <InquirySuccessAnimation />
      ) : message ? (
        <p role="status">{message}</p>
      ) : null}
      {error && <p role="alert">{error}</p>}

      {retryId !== null && (
        <button
          type="button"
          disabled={busy}
          onClick={handleRetry}
        >
          Retry Email
        </button>
      )}
    </main>
  )
}
