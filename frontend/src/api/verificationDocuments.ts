export type CredentialDocumentType =
  | 'qualifications_declaration'
  | 'trustline_registration'
  | 'mandated_reporter_training'
  | 'professional_training'

export type CredentialDocumentStatus =
  | 'pending'
  | 'accepted'
  | 'rejected'

export interface CredentialDocument {
  document_type: CredentialDocumentType
  content_type: string
  size_bytes: number
  status: CredentialDocumentStatus
  uploaded_at: string
}

interface DocumentsResponse {
  documents: CredentialDocument[]
}

export const MAX_CREDENTIAL_BYTES = 10 * 1024 * 1024

const BASE_URL = '/api/verification/documents'

async function readResponse(
  response: Response,
): Promise<DocumentsResponse> {
  const data = await response.json()

  if (!response.ok) {
    throw new Error(
      typeof data.detail === 'string'
        ? data.detail
        : 'Unable to process your credential document.',
    )
  }

  return data
}

export async function fetchCredentialDocuments():
  Promise<DocumentsResponse> {
  const response = await fetch(BASE_URL, {
    method: 'GET',
    credentials: 'same-origin',
    cache: 'no-store',
  })

  return readResponse(response)
}

export async function uploadCredentialDocument(
  documentType: CredentialDocumentType,
  file: File,
): Promise<DocumentsResponse> {
  if (!file.size) {
    throw new Error('Select a credential document.')
  }

  if (file.size > MAX_CREDENTIAL_BYTES) {
    throw new Error('Document must not exceed 10 MB.')
  }

  const response = await fetch(
    `${BASE_URL}/${encodeURIComponent(documentType)}`,
    {
      method: 'PUT',
      credentials: 'same-origin',
      cache: 'no-store',
      headers: {
        'Content-Type': 'application/octet-stream',
      },
      body: file,
    },
  )

  return readResponse(response)
}
