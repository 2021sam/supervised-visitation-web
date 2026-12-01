import type { AcceptedAgreement } from './agreements'

export interface AdministratorSession {
  authorized: boolean
  email: string
}

export type ApplicationStatus =
  | 'draft'
  | 'pending'
  | 'approved'
  | 'additional_information_required'
  | 'rejected'
  | 'revoked'

export type ApplicationStatusFilter = ApplicationStatus | 'all'

export interface ReviewApplication {
  verification_id: number
  account_email: string
  court_listed: 'yes' | 'no' | 'unsure'
  state_code: string
  status: ApplicationStatus
  submitted_at: string | null
  updated_at: string
  first_name: string | null
  last_name: string | null
  provider_type: string | null
  business_name: string | null
  county: string | null
  document_count: number
  accepted_document_count: number
}

export interface ReviewDocument {
  document_id: number
  document_type: string
  content_type: string
  size_bytes: number
  sha256: string
  status: 'pending' | 'accepted' | 'rejected'
  reviewed_by: string | null
  review_notes: string | null
  reviewed_at: string | null
  uploaded_at: string
}

export interface ReviewDetails {
  application: {
    verification_id: number
    account_email: string
    court_listed: 'yes' | 'no' | 'unsure'
    court_directory_url: string | null
    state_code: string
    status: ApplicationStatus
    submission_revision: number
    submitted_at: string | null
  }
  profile: Record<string, unknown> | null
  agreements: AcceptedAgreement[]
  documents: ReviewDocument[]
  court_evidence: Record<string, unknown>[]
  identity_checks: Record<string, unknown>[]
  latest_identity_check: Record<string, unknown> | null
  qualification_checks: Record<string, unknown>[]
  latest_qualification_checks: Record<
    string, Record<string, unknown>
  >
  review_events: Record<string, unknown>[]
}

async function adminRequest<T>(
  endpoint: string,
): Promise<T> {
  const response = await fetch(`/api/admin/${endpoint}`, {
    credentials: 'same-origin',
    cache: 'no-store',
  })

  if (response.status === 401) {
    throw new Error('Please sign in first.')
  }

  if (response.status === 403) {
    throw new Error('Administrator access required.')
  }

  if (!response.ok) {
    throw new Error('Unable to complete administrator request.')
  }

  return await response.json() as T
}

export function fetchAdministratorSession() {
  return adminRequest<AdministratorSession>('session')
}

export function fetchApplications(
  status: ApplicationStatusFilter = 'all',
) {
  return adminRequest<{
    applications: ReviewApplication[]
  }>(`applications?status=${encodeURIComponent(status)}`)
}

export function fetchApplicationDetails(
  verificationId: number,
) {
  return adminRequest<ReviewDetails>(
    `applications/${verificationId}`,
  )
}


export async function signInWithReviewToken(token: string) {
  const response = await fetch('/api/admin/signin', {
    method: 'POST',
    credentials: 'same-origin',
    cache: 'no-store',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ token }),
  })

  if (!response.ok) {
    throw new Error(
      response.status === 400
        ? 'Review link is invalid, expired or already used.'
        : 'Unable to authorize administrator access.',
    )
  }

  return await response.json() as AdministratorSession & {
    verification_id: number
  }
}


export function credentialUrl(
  verificationId: number,
  documentId: number,
) {
  return `/api/admin/applications/${verificationId}/documents/${documentId}`
}

export async function reviewCredential(
  verificationId: number,
  document: ReviewDocument,
  submissionRevision: number,
  decision: 'accepted' | 'rejected',
  notes: string | null = null,
) {
  const response = await fetch(
    `${credentialUrl(verificationId, document.document_id)}/review`,
    {
      method: 'POST',
      credentials: 'same-origin',
      cache: 'no-store',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        decision,
        expected_sha256: document.sha256,
        expected_submission_revision: submissionRevision,
        notes,
      }),
    },
  )

  if (!response.ok) {
    const result = await response.json().catch(() => null)

    throw new Error(
      typeof result?.detail === 'string'
        ? result.detail
        : 'Unable to save credential decision.',
    )
  }

  return await response.json()
}


export interface VerificationRequirements {
  verification_method: 'court_directory' | 'credential_review'
  identity_required: boolean
  court_evidence_required: boolean
  qualification_requirements: string[] | null
  policy_configured: boolean
}

export function fetchVerificationRequirements(
  verificationId: number,
) {
  return adminRequest<VerificationRequirements>(
    `applications/${verificationId}/requirements`,
  )
}

export async function saveVerificationCheck(
  verificationId: number,
  endpoint: 'identity' | 'qualifications',
  payload: Record<string, unknown>,
) {
  const response = await fetch(
    `/api/admin/applications/${verificationId}/${endpoint}`,
    {
      method: 'POST',
      credentials: 'same-origin',
      cache: 'no-store',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    },
  )

  if (!response.ok) {
    const result = await response.json().catch(() => null)

    throw new Error(
      typeof result?.detail === 'string'
        ? result.detail
        : 'Unable to save verification check.',
    )
  }

  return await response.json()
}


export type FinalApplicationDecision =
  | 'approved'
  | 'rejected'
  | 'additional_information_required'

export async function saveApplicationDecision(
  verificationId: number,
  submissionRevision: number,
  decision: FinalApplicationDecision,
  verificationMethod: VerificationRequirements['verification_method'],
  notes: string | null,
) {
  const response = await fetch(
    `/api/admin/applications/${verificationId}/decision`,
    {
      method: 'POST',
      credentials: 'same-origin',
      cache: 'no-store',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        expected_submission_revision: submissionRevision,
        decision,
        verification_method: verificationMethod,
        notes,
      }),
    },
  )

  if (!response.ok) {
    const result = await response.json().catch(() => null)

    throw new Error(
      typeof result?.detail === 'string'
        ? result.detail
        : 'Unable to save application decision.',
    )
  }

  return await response.json()
}


export interface CourtCandidate {
  supervisor_id: number
  name: string
  phone: string | null
  email: string | null
  county: string
  court_url: string
  source_url: string
  validated_at: string | null
  state_code: string
  matching_evidence: string[]
}

export interface CourtCandidates {
  verification_id: number
  status: string
  candidate_count: number
  candidates: CourtCandidate[]
}

export function fetchCourtCandidates(
  verificationId: number,
) {
  return adminRequest<CourtCandidates>(
    `applications/${verificationId}/candidates`,
  )
}

export async function saveCourtEvidence(
  verificationId: number,
  payload: Record<string, unknown>,
) {
  const response = await fetch(
    `/api/admin/applications/${verificationId}/court-evidence`,
    {
      method: 'POST',
      credentials: 'same-origin',
      cache: 'no-store',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    },
  )

  if (!response.ok) {
    const result = await response.json().catch(() => null)

    throw new Error(
      typeof result?.detail === 'string'
        ? result.detail
        : 'Unable to save court evidence.',
    )
  }

  return await response.json()
}
