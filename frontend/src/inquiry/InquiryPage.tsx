import { useEffect, useState } from 'react'
import { fetchSession } from '../api/auth'
import {
  fetchInquiry,
  fetchInquirySupervisor,
} from '../api/inquiry'
import type {
  InquiryData,
  InquirySupervisor,
} from '../api/inquiry'
import AuthPanel from '../auth/AuthPanel'
import InquiryForm from './InquiryForm'
import './InquiryForm.css'

export default function InquiryPage() {
  const supervisorId = Number(
    new URLSearchParams(window.location.search)
      .get('supervisor_id')
  )

  const [supervisor, setSupervisor] =
    useState<InquirySupervisor | null>(null)

  const [data, setData] = useState<InquiryData | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true

    async function load() {
      try {
        if (!Number.isSafeInteger(supervisorId) || supervisorId >= 0) {
          throw new Error('Invalid Supervisor.')
        }

        const recipient = await fetchInquirySupervisor(supervisorId)
        const session = await fetchSession()

        if (!active) return
        setSupervisor(recipient)

        if (session.authenticated) {
          const inquiry = await fetchInquiry()
          if (active) setData(inquiry)
        }
      } catch (err) {
        if (active) setError((err as Error).message)
      } finally {
        if (active) setLoading(false)
      }
    }

    void load()
    return () => { active = false }
  }, [supervisorId])

  return (
    <>
      <nav className="inquiry-navigation">
        <a href="/">Return to Directory</a>
      </nav>

      {loading ? (
        <p role="status">Loading inquiry...</p>
      ) : error ? (
        <p role="alert">{error}</p>
      ) : supervisor && data ? (
        <InquiryForm
          data={data}
          supervisorId={supervisor.supervisor_id}
          supervisorName={supervisor.name}
        />
      ) : supervisor ? (
        <main className="inquiry-form">
          <h1>Visitation Inquiry</h1>
          <h2>Supervisor: {supervisor.name}</h2>
          <p>Verify your email to continue.</p>
          <AuthPanel supervisorId={supervisorId} />
        </main>
      ) : null}
    </>
  )
}
