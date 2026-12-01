export interface AcceptedAgreement {
  text: string
  sha256: string
  accepted_at: string
  publication_consent: number
}

export interface ProviderAgreement {
  version: string
  sha256: string
  text: string
  accepted: boolean
  history?: AcceptedAgreement[]
}

async function request(
  values?: Record<string, string | boolean>,
): Promise<ProviderAgreement> {
  const response = await fetch(
    '/api/registration/profile/agreement',
    {
      method: values ? 'POST' : 'GET',
      credentials: 'same-origin',
      cache: 'no-store',
      headers: { 'Content-Type': 'application/json' },
      body: values ? JSON.stringify(values) : undefined,
    },
  )

  const data = await response.json()

  if (!response.ok) {
    throw new Error(
      typeof data.detail === 'string'
        ? data.detail
        : 'Unable to process provider agreement.',
    )
  }

  return data
}

export const fetchAgreement = () => request()

export const acceptAgreement = (
  agreement: ProviderAgreement,
) => request({
  version: agreement.version,
  sha256: agreement.sha256,
  agreement_accepted: true,
  publication_consent: true,
})
