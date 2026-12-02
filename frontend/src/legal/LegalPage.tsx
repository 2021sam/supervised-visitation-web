import { useEffect, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import { legalDocuments } from './documents'
import type { LegalDocument } from './documents'
import './Legal.css'

export default function LegalPage() {
  const documentKey = window.location.pathname
    .replace(/^\/legal\//, '')
    .replace(/\/$/, '')

  const valid = Object.hasOwn(legalDocuments, documentKey)
  const title = valid
    ? legalDocuments[documentKey as LegalDocument]
    : 'Legal document not found'

  const [content, setContent] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(valid)

  useEffect(() => {
    if (!valid) return

    const controller = new AbortController()

    fetch(`/api/legal/${documentKey}`, {
      cache: 'no-store',
      signal: controller.signal,
    })
      .then(response => {
        if (!response.ok) {
          throw new Error('Unable to load legal document.')
        }
        return response.text()
      })
      .then(setContent)
      .catch(err => {
        if (!controller.signal.aborted) {
          setError(err.message)
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoading(false)
        }
      })

    return () => controller.abort()
  }, [documentKey, valid])

  return (
    <main className="legal-page">
      <a href="/">← Return to Directory</a>

      {!valid && <h1>{title}</h1>}
      {loading && <p>Loading {title}...</p>}
      {error && <p role="alert">{error}</p>}

      {content && (
        <article>
          <ReactMarkdown>{content}</ReactMarkdown>
        </article>
      )}
    </main>
  )
}
