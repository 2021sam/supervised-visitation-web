import { useEffect, useState } from 'react'
import { fetchProfile, saveContactVisibility } from '../api/registration'
import './ContactVisibility.css'

type Field = 'phone_visibility' | 'email_visibility'

export default function ContactVisibility({
  profileStatus,
}: {
  profileStatus: string
}) {
  const [settings, setSettings] = useState({
    phone_visibility: 'hidden',
    email_visibility: 'hidden',
  })
  const [visible, setVisible] = useState({
    phone: false,
    email: false,
  })
  const [saving, setSaving] = useState<Field | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    fetchProfile()
      .then(({ profile, contact_status }) => {
        setSettings({
          phone_visibility: Number(profile?.contact_publication) === 1
            ? String(profile?.phone_visibility ?? 'hidden')
            : 'hidden',
          email_visibility: Number(profile?.contact_publication) === 1
            ? String(profile?.email_visibility ?? 'hidden')
            : 'hidden',
        })
        setVisible(contact_status ?? {
          phone: false,
          email: false,
        })
        setError('')
      })
      .catch(err => setError(err.message))
      .finally(() => setLoading(false))
  }, [profileStatus])

  async function change(field: Field, value: string) {
    setSaving(field)
    setError('')

    try {
      const result = await saveContactVisibility(field, value)

      if (result.publication_success === false) {
        throw new Error('Directory update failed. Please retry.')
      }

      setSettings({
        phone_visibility: Number(result.profile?.contact_publication) === 1
            ? String(result.profile?.phone_visibility ?? 'hidden')
            : 'hidden',
        email_visibility: Number(result.profile?.contact_publication) === 1
            ? String(result.profile?.email_visibility ?? 'hidden')
            : 'hidden',
      })
      setVisible(result.contact_status ?? {
        phone: false,
        email: false,
      })
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setSaving(null)
    }
  }

  return (
    <details className="contact-visibility" open>
      <summary>Publish Contact Visibility</summary>

      {(['phone_visibility', 'email_visibility'] as const).map(field => (
        <label className="contact-visibility-row" key={field}>
          <span>{field === 'phone_visibility' ? 'Phone' : 'Email'}</span>

          <span className="contact-visibility-status" aria-live="polite">
            {visible[field === 'phone_visibility' ? 'phone' : 'email']
              ? '🌐 Visible'
              : '🔒 Hidden'}
            {saving === field && (
              <span className="contact-spinner" />
            )}
          </span>

          <select
            value={settings[field]}
            disabled={loading || saving !== null}
            onChange={event => void change(field, event.target.value)}
          >
            <option value="public">Public</option>
            {settings[field] === 'verified' && (
              <option value="verified">Verified users only</option>
            )}
            <option value="hidden">Private</option>
          </select>
        </label>
      ))}

      <small>Changes are saved automatically.</small>
      {error && <p className="contact-visibility-error" role="alert">{error}</p>}
    </details>
  )
}
