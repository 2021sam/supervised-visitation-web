import {
  fetchAdministratorSession,
  signInWithReviewToken,
} from '../api/administration'

import type {
  AdministratorSession,
} from '../api/administration'

interface AdministratorAccess {
  session: AdministratorSession
  verificationId: number | null
}

let accessRequest: Promise<AdministratorAccess> | null = null

async function resolveAccess(): Promise<AdministratorAccess> {
  const token = new URLSearchParams(
    window.location.hash.slice(1),
  ).get('token')

  if (!token) {
    return {
      session: await fetchAdministratorSession(),
      verificationId: null,
    }
  }

  window.history.replaceState(null, '', '/admin')

  const result = await signInWithReviewToken(token)

  return {
    session: {
      authorized: result.authorized,
      email: result.email,
    },
    verificationId: result.verification_id,
  }
}

export function resolveAdministratorAccess() {
  if (!accessRequest) {
    accessRequest = resolveAccess()
  }

  return accessRequest
}
