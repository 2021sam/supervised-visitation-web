export type ProfileValue = string | number | null
export type Profile = Record<string, ProfileValue>

import type { PreferredLocation } from '../types/preferredLocation'

export type ProfilePayload = Record<
  string,
  ProfileValue | PreferredLocation[]
> & {
  preferred_locations?: PreferredLocation[]
}

export interface RegistrationResponse {
  account_email: string
  profile: ProfilePayload | null
  publication_success?: boolean | null
  contact_status?: {
    phone: boolean
    email: boolean
  }
}

async function request(values?: ProfilePayload): Promise<RegistrationResponse> {
  const response = await fetch('/api/registration/profile', {
    method: values ? 'PATCH' : 'GET',
    credentials: 'same-origin',
    cache: 'no-store',
    headers: { 'Content-Type': 'application/json' },
    body: values ? JSON.stringify(values) : undefined,
  })

  const data = await response.json()

  if (!response.ok) {
    throw new Error(
      typeof data.detail === 'string'
        ? data.detail
        : 'Unable to load or save your profile.',
    )
  }

  return data
}

export const fetchProfile = () => request()
export const saveProfile = (values: ProfilePayload) => request(values)

export type PublicationAction = 'publish' | 'publish_with_contact' | 'hide' | 'delete'

export async function changePublication(
  action: PublicationAction,
): Promise<RegistrationResponse> {
  const response = await fetch('/api/registration/profile/action', {
    method: 'POST',
    credentials: 'same-origin',
    cache: 'no-store',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ action }),
  })

  const data = await response.json()

  if (!response.ok) {
    throw new Error(
      typeof data.detail === 'string'
        ? data.detail
        : 'Unable to update your listing.',
    )
  }

  return data
}

export async function saveContactVisibility(
  field: 'phone_visibility' | 'email_visibility',
  visibility: string,
): Promise<RegistrationResponse> {
  const response = await fetch(
    '/api/registration/profile/contact-visibility',
    {
      method: 'PATCH',
      credentials: 'same-origin',
      cache: 'no-store',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ field, visibility }),
    },
  )

  const data = await response.json()

  if (!response.ok) {
    throw new Error(
      typeof data.detail === 'string'
        ? data.detail
        : 'Unable to update contact visibility.',
    )
  }

  return data
}
