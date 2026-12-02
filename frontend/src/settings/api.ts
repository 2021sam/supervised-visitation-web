export interface BusinessSettings {
  business_name: string
  legal_operator: string
  business_structure: string
  website_name: string
  website_url: string
  contact_email: string
}

async function requestSettings(values?: BusinessSettings) {
  const response = await fetch('/api/admin/settings/business', {
    method: values ? 'PUT' : 'GET',
    credentials: 'same-origin',
    cache: 'no-store',
    ...(values ? {
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(values),
    } : {}),
  })

  if (!response.ok) {
    const result = await response.json().catch(() => null)
    throw new Error(
      typeof result?.detail === 'string'
        ? result.detail
        : 'Unable to complete settings request.',
    )
  }

  return await response.json() as BusinessSettings
}

export const fetchBusinessSettings = () => requestSettings()

export const saveBusinessSettings = (values: BusinessSettings) =>
  requestSettings(values)

export async function fetchPublicBusinessSettings() {
  const response = await fetch('/api/settings/business', {
    cache: 'no-store',
  })

  if (!response.ok) {
    throw new Error('Unable to load public business information.')
  }

  return await response.json() as BusinessSettings
}
