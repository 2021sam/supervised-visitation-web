import type { CRMRecords } from '../crm/types'

export async function fetchCRM(email: string): Promise<{
  exists: boolean
  records: CRMRecords
}> {
  const response = await fetch('/api/crm', {
    credentials: 'same-origin',
    cache: 'no-store',
    headers: {
      'X-CRM-Account': email.trim().toLowerCase(),
    },
  })

  if (!response.ok) {
    throw new Error('Unable to load CRM records.')
  }

  return response.json()
}

export async function saveCRM(records: CRMRecords, email: string): Promise<void> {
  const response = await fetch('/api/crm', {
    method: 'PUT',
    credentials: 'same-origin',
    headers: {
      'Content-Type': 'application/json',
      'X-CRM-Account': email.trim().toLowerCase(),
    },
    body: JSON.stringify(records),
  })

  if (!response.ok) {
    throw new Error('Unable to save CRM records.')
  }
}
