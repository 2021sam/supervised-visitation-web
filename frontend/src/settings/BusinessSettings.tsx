import { useEffect, useState } from 'react'
import {
  fetchBusinessSettings,
  saveBusinessSettings,
} from './api'
import type { BusinessSettings as Settings } from './api'
import './BusinessSettings.css'

const fields: [keyof Settings, string, string][] = [
  ['business_name', 'Business Name', 'text'],
  ['legal_operator', 'Legal Owner / Operator', 'text'],
  ['business_structure', 'Business Structure', 'text'],
  ['website_name', 'Website Name', 'text'],
  ['website_url', 'Website URL', 'url'],
  ['contact_email', 'Public Contact Email', 'email'],
]

export default function BusinessSettings() {
  const [values, setValues] = useState<Settings | null>(null)
  const [saved, setSaved] = useState<Settings | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  useEffect(() => {
    let active = true

    fetchBusinessSettings()
      .then(data => {
        if (active) {
          setValues(data)
          setSaved(data)
        }
      })
      .catch(err => {
        if (active) setError(err.message)
      })

    return () => { active = false }
  }, [])

  const dirty = JSON.stringify(values) !== JSON.stringify(saved)

  async function save() {
    if (!values || !dirty) return

    setBusy(true)
    setError('')
    setMessage('')

    try {
      const result = await saveBusinessSettings(values)
      setValues(result)
      setSaved(result)
      setMessage('Settings saved.')
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <details className="business-settings">
      <summary>Business Settings</summary>

      {values && (
        <form onSubmit={event => {
          event.preventDefault()
          void save()
        }}>
          {fields.map(([key, label, type]) => (
            <label key={key}>
              {label}
              <input
                type={type}
                required
                disabled={busy}
                value={values[key]}
                onChange={event => {
                  setValues({
                    ...values,
                    [key]: event.target.value,
                  })
                  setMessage('')
                }}
              />
            </label>
          ))}

          <p className="business-settings-note">
            Changes to the legal business identity may require
            renewed supervisor agreement acceptance.
          </p>

          <button
            type="submit"
            disabled={!dirty || busy}
          >
            {busy ? 'Saving...' : 'Save Settings'}
          </button>
        </form>
      )}

      {!values && !error && <p>Loading settings...</p>}
      {error && <p role="alert">{error}</p>}
      {message && <p role="status">{message}</p>}
    </details>
  )
}
