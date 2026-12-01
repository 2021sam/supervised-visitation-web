export type CourtListed = 'yes' | 'no' | 'unsure'

export type VerificationStatus =
  | 'draft'
  | 'pending'
  | 'approved'
  | 'additional_information_required'
  | 'rejected'
  | 'revoked'

export interface VerificationPayload {
  court_listed: CourtListed
  state_code: string
  court_directory_url: string | null
}

export interface VerificationApplication
  extends VerificationPayload {
  status: VerificationStatus
  court_confirmed?: boolean | number
  submitted_at: string | null
  approved_at: string | null
  expires_at: string | null
  decision_message?: string | null
}

export interface VerificationResponse {
  application: VerificationApplication | null
}

async function request(
  values?: VerificationPayload,
): Promise<VerificationResponse> {
  const response = await fetch(
    '/api/verification/application',
    {
      method: values ? 'PATCH' : 'GET',
      credentials: 'same-origin',
      cache: 'no-store',
      headers: {
        'Content-Type': 'application/json',
      },
      body: values
        ? JSON.stringify(values)
        : undefined,
    },
  )

  const data = await response.json()

  if (!response.ok) {
    throw new Error(
      typeof data.detail === 'string'
        ? data.detail
        : 'Unable to load or save your verification application.',
    )
  }

  return data
}

export const fetchVerification = () => request()

export const saveVerification = (
  values: VerificationPayload,
) => request(values)

export async function submitVerification(): Promise<VerificationResponse> {
  const response = await fetch('/api/verification/submit', {
    method: 'POST',
    credentials: 'same-origin',
    cache: 'no-store',
  })

  const data = await response.json()

  if (!response.ok) {
    throw new Error(
      typeof data.detail === 'string'
        ? data.detail
        : 'Unable to submit your verification application.',
    )
  }

  return data
}

export interface CourtMatch {
  status:
    | 'profile_required'
    | 'exact_match'
    | 'candidates_found'
    | 'not_found'
  source_url?: string
  candidates: {
    supervisor_id: number
    name: string
    county: string
  }[]
}

export async function fetchCourtMatch(): Promise<CourtMatch> {
  const response = await fetch('/api/verification/court-match', {
    credentials: 'same-origin',
    cache: 'no-store',
  })

  if (!response.ok) {
    throw new Error('Unable to search court directories.')
  }

  return response.json()
}
