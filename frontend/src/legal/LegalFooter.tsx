import { useEffect, useState } from 'react'
import { legalDocuments } from './documents'
import { fetchPublicBusinessSettings } from '../settings/api'
import type { BusinessSettings } from '../settings/api'
import './Legal.css'

export default function LegalFooter() {
  const [business, setBusiness] =
    useState<BusinessSettings | null>(null)

  const [error, setError] = useState(false)

  useEffect(() => {
    let active = true

    fetchPublicBusinessSettings()
      .then(data => {
        if (active) setBusiness(data)
      })
      .catch(() => {
        if (active) setError(true)
      })

    return () => { active = false }
  }, [])

  return (
    <footer className="legal-footer">
      <nav aria-label="Legal information">
        {Object.entries(legalDocuments).map(([key, title]) => (
          <a key={key} href={`/legal/${key}`}>
            {title}
          </a>
        ))}
      </nav>

      {business && (
        <>
          <p>
            {business.website_name} — {business.business_name}
          </p>
          <p>
            Operated by {business.legal_operator}
            {' · '}{business.business_structure}
          </p>
          <p>
            Contact: <a href={`mailto:${business.contact_email}`}>
              {business.contact_email}
            </a>
          </p>
        </>
      )}

      {error && (
        <p>Business contact information temporarily unavailable.</p>
      )}
    </footer>
  )
}
