export const legalDocuments = {
  terms: 'Terms of Use',
  privacy: 'Privacy Policy',
  verification: 'Verification and Safety Disclaimer',
  safety: 'Safety Guidelines',
  'supervisor-agreement': 'Supervisor Participation Agreement',
} as const

export type LegalDocument = keyof typeof legalDocuments
