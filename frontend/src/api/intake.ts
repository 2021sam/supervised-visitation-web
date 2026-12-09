import type { InquiryValues, InquiryFields } from './inquiry'

export interface IntakeData {
  submission_id: number
  role: 'supervisor' | 'client'
  client_email: string
  authorized: boolean
  submitted: boolean
  submitted_at: string | null
  submission_email_sent: boolean
  email_sent: boolean
  fields: InquiryFields
  yes_no_unknown_fields: string[]
  checkbox_fields: string[]
  form_data: InquiryValues
}

async function intakeRequest<T>(
  endpoint: string,
  method = 'GET',
  body?: object,
): Promise<T> {
  const response = await fetch(`/api/intake${endpoint}`, {
    method,
    credentials: 'same-origin',
    cache: 'no-store',
    body: body ? JSON.stringify(body) : undefined,
    headers: { 'Content-Type': 'application/json' },
  })

  const data = await response.json()

  if (!response.ok) {
    throw new Error(
      typeof data.detail === 'string'
        ? data.detail
        : 'Unable to complete your intake.',
    )
  }

  return data as T
}

export function fetchIntake(submissionId: number) {
  return intakeRequest<IntakeData>(`/${submissionId}`)
}

export function authorizeIntake(submissionId: number) {
  return intakeRequest<{
    submission_id: number
    authorized: boolean
    email_sent: boolean
  }>(`/${submissionId}/authorize`, 'POST')
}

export function saveIntake(
  submissionId: number,
  values: InquiryValues,
) {
  return intakeRequest<IntakeData>(
    `/${submissionId}`, 'PUT', values,
  )
}


export function submitIntake(
  submissionId: number,
  values: InquiryValues,
) {
  return intakeRequest<IntakeData>(
    `/${submissionId}/submit`,
    'POST',
    values,
  )
}
