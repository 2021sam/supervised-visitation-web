import { useEffect, useState } from 'react'

import {
  fetchCredentialDocuments,
  uploadCredentialDocument,
} from '../api/verificationDocuments'

import type {
  CredentialDocument,
  CredentialDocumentType,
} from '../api/verificationDocuments'

import './CredentialDocuments.css'

const CREDENTIALS: {
  type: CredentialDocumentType
  label: string
}[] = [
  {
    type: 'qualifications_declaration',
    label: 'Professional Qualifications Declaration — FL-324(P) or equivalent',
  },
  {
    type: 'trustline_registration',
    label: 'TrustLine Registration Approval Letter',
  },
  {
    type: 'mandated_reporter_training',
    label: 'Mandated Reporter Training Certificate',
  },
  {
    type: 'professional_training',
    label: '24-Hour Professional Training Certificate',
  },
]

interface Props {
  disabled?: boolean
  onClose: () => void
}

export default function CredentialDocuments({
  disabled = false,
  onClose,
}: Props) {
  const [documents, setDocuments] =
    useState<CredentialDocument[]>([])

  const [loading, setLoading] = useState(true)
  const [loadFailed, setLoadFailed] = useState(false)

  const [uploading, setUploading] =
    useState<CredentialDocumentType | null>(null)

  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  useEffect(() => {
    let active = true

    fetchCredentialDocuments()
      .then((result) => {
        if (active) {
          setDocuments(result.documents)
        }
      })
      .catch((err: Error) => {
        if (active) {
          setError(err.message)
          setLoadFailed(true)
        }
      })
      .finally(() => {
        if (active) {
          setLoading(false)
        }
      })

    return () => {
      active = false
    }
  }, [])

  async function upload(
    documentType: CredentialDocumentType,
    file: File,
  ) {
    if (disabled || uploading || loading || loadFailed) {
      return
    }

    setUploading(documentType)
    setError('')
    setMessage('')

    try {
      const result = await uploadCredentialDocument(
        documentType,
        file,
      )

      setDocuments(result.documents)
      setMessage('Credential document uploaded successfully.')
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setUploading(null)
    }
  }

  const uploadedCount = CREDENTIALS.filter(
    (credential) =>
      documents.some(
        (document) =>
          document.document_type === credential.type,
      ),
  ).length

  const acceptedCount = CREDENTIALS.filter(
    (credential) =>
      documents.some(
        (document) =>
          document.document_type === credential.type &&
          document.status === 'accepted',
      ),
  ).length

  if (loading) {
    return <p>Loading credential documents...</p>
  }

  return (
    <fieldset className="credential-documents">
      <legend>Professional Credential Documents</legend>

      <button
        type="button"
        className="credential-close"
        aria-label="Close credential documents"
        title="Close"
        disabled={uploading !== null}
        onClick={onClose}
      >
        ×
      </button>

      <p>
        Please provide the following credentials for
        professional verification.
      </p>

      <div className="credential-progress">
        <strong>
          {uploadedCount} of {CREDENTIALS.length} uploaded
        </strong>

        <span>
          {acceptedCount} of {CREDENTIALS.length} accepted
        </span>

        <progress
          value={uploadedCount}
          max={CREDENTIALS.length}
          aria-label="Credential upload progress"
        />
      </div>

      {CREDENTIALS.map((credential) => {
        const document = documents.find(
          (item) =>
            item.document_type === credential.type,
        )

        const status = document?.status ?? 'missing'

        return (
          <div
            key={credential.type}
            className="credential-document"
          >
            <strong>{credential.label}</strong>

            <span
              className={`credential-status credential-status-${status}`}
            >
              {status === 'missing' && 'Not uploaded'}
              {status === 'pending' && 'Pending review'}
              {status === 'accepted' && 'Accepted'}
              {status === 'rejected' && 'Replacement required'}
            </span>

            {document && (
              <small>
                {(document.size_bytes / 1024).toFixed(1)} KB
              </small>
            )}

            {!disabled && (
              <label>
                {document
                  ? 'Replace document'
                  : 'Upload document'}

                <input
                  type="file"
                  accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
                  disabled={
                    uploading !== null || loadFailed
                  }
                  onChange={(event) => {
                    const file = event.target.files?.[0]

                    event.target.value = ''

                    if (file) {
                      void upload(credential.type, file)
                    }
                  }}
                />
              </label>
            )}

            {uploading === credential.type && (
              <small role="status">Uploading...</small>
            )}

            <small>
              PDF, JPEG or PNG — maximum 10 MB
            </small>
          </div>
        )
      })}

      <p className="credential-privacy">
        Credential documents are private and are not
        displayed in the public directory.
        Do not upload confidential court case records,
        client information or government-issued identification.
      </p>

      {message && <p role="status">{message}</p>}
      {error && <p role="alert">{error}</p>}
    </fieldset>
  )
}
