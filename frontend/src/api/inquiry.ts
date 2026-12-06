export type InquiryValues = Record<string, string>

export type InquiryFields = Record<
  string,
  Record<string, string>
>

export interface SavedInquiry {
  inquiry_id: number
  form_data: InquiryValues
  created_at: string
  updated_at: string
}

export interface InquiryAllowance {
  total_submissions: number
  daily_limit: number
  daily_used: number
  daily_remaining: number
  annual_limit: number
  annual_used: number
  annual_remaining: number
  remaining: number
  next_available_at: string | null
}

export interface InquiryData {
  email: string
  fields: InquiryFields
  inquiry: SavedInquiry | null
  allowance: InquiryAllowance
}

export interface SubmissionResult {
  submission_id: number
  email_sent: boolean
  message?: string
}

async function inquiryRequest<T>(
  endpoint = '',
  method = 'GET',
  body?: object,
): Promise<T> {
  const response = await fetch(`/api/inquiry${endpoint}`, {
    method,
    credentials: 'same-origin',
    cache: 'no-store',
    headers: { 'Content-Type': 'application/json' },
    body: body ? JSON.stringify(body) : undefined,
  })

  const data = await response.json()

  if (!response.ok) {
    throw new Error(
      typeof data.detail === 'string'
        ? data.detail
        : 'Unable to complete your inquiry.',
    )
  }

  return data as T
}

export function fetchInquiry() {
  return inquiryRequest<InquiryData>()
}

export function saveInquiry(values: InquiryValues) {
  return inquiryRequest<SavedInquiry>('', 'PUT', values)
}

export function submitInquiry(
  supervisorId: number,
  consent: boolean,
  values: InquiryValues,
) {
  return inquiryRequest<SubmissionResult>(
    '/submit',
    'POST',
    {
      supervisor_id: supervisorId,
      consent,
      form_data: values,
    },
  )
}

export function retryInquiry(submissionId: number) {
  return inquiryRequest<SubmissionResult>(
    `/retry/${submissionId}`,
    'POST',
  )
}

export interface InquirySupervisor {
  supervisor_id: number
  name: string
}

export function fetchInquirySupervisor(supervisorId: number) {
  return inquiryRequest<InquirySupervisor>(
    `/supervisor/${supervisorId}`
  )
}
