import { useEffect, useState } from 'react'
import {
  fetchVerification,
  currentCourtValidation,
  saveVerification,
  submitVerification,
} from '../api/verification'
import type {
  VerificationApplication,
} from '../api/verification'
import type {
  VerificationSelection,
} from './ProfessionalVerification'

export function useVerification() {
  const [selection, setSelection] =
    useState<VerificationSelection>({
      courtListed: '',
      courtDirectoryUrl: '',
    })

  const [application, setApplication] =
    useState<VerificationApplication | null>(null)

  const validationResult = currentCourtValidation(application)

  const [refreshVersion, setRefreshVersion] = useState(0)
  const [processing, setProcessing] = useState(false)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  useEffect(() => {
    let active = true

    fetchVerification()
      .then(({ application }) => {
        if (!active) return

        setApplication(application)

        if (application) {
          setSelection({
            courtListed: application.court_listed,
            courtDirectoryUrl:
              application.court_directory_url ?? '',
          })
        }
      })
      .catch((err: Error) => {
        if (active) setError(err.message)
      })
      .finally(() => {
        if (active) setLoading(false)
      })

    return () => { active = false }
  }, [])

  useEffect(() => {
    if (
      !application?.court_directory_url ||
      application.court_confirmed ||
      (validationResult && validationResult.status !== 'processing') ||
      application.court_listed !== 'yes' ||
      !['draft', 'pending'].includes(application.status)
    ) {
      setProcessing(false)
      return
    }

    setProcessing(true)
    let active = true
    let attempts = 0

    const timer = window.setInterval(async () => {
      if (++attempts >= 65) {
        window.clearInterval(timer)
        setProcessing(false)
      }

      try {
        const result = await fetchVerification()
        if (active && result.application) {
          setApplication(result.application)
        }
      } catch {
        // Preserve the last successfully loaded status.
      }
    }, 5000)

    return () => {
      active = false
      window.clearInterval(timer)
    }
  }, [
    application?.court_directory_url,
    application?.court_confirmed,
    application?.court_listed,
    application?.status,
    refreshVersion,
    application?.submission_revision,
    validationResult?.status,
  ])

  async function refresh() {
    try {
      const result = await fetchVerification()
      setApplication(result.application)
      setRefreshVersion(value => value + 1)
    } catch (err) {
      setError((err as Error).message)
    }
  }

  function updateSelection(next: VerificationSelection) {
    setSelection(next)
    setMessage('')
    setError('')
  }

  async function save(stateCode: string, next = selection) {
    if (loading || saving || submitting) return

    if (!next.courtListed) {
      setError('Please select a verification pathway.')
      return
    }

    setSaving(true)
    setError('')
    setMessage('')

    try {
      const result = await saveVerification({
        court_listed: next.courtListed,
        state_code: stateCode,
        court_directory_url:
          next.courtDirectoryUrl.trim() || null,
      })

      setApplication(result.application)

      if (result.application) {
        setSelection({
          courtListed: result.application.court_listed,
          courtDirectoryUrl:
            result.application.court_directory_url ?? '',
        })
      }

      setMessage('Your verification selection has been saved.')
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setSaving(false)
    }
  }

  async function submit(stateCode: string) {
    if (loading || saving || submitting) return

    if (!application) {
      setError('Save your verification selection first.')
      return
    }

    if (
      application.status !== 'draft' &&
      application.status !== 'additional_information_required'
    ) {
      setError('This verification application cannot be submitted.')
      return
    }

    if (
      application.state_code !== stateCode ||
      application.court_listed !== selection.courtListed ||
      (application.court_directory_url ?? '') !==
        selection.courtDirectoryUrl.trim()
    ) {
      setError('Save your current verification selection first.')
      return
    }

    setSubmitting(true)
    setError('')
    setMessage('')

    try {
      const result = await submitVerification()

      setApplication(result.application)

      setMessage(
        'Your application has been submitted for professional review.',
      )
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setSubmitting(false)
    }
  }

  const editable =
    !application ||
    application.status === 'draft' ||
    application.status === 'additional_information_required'

  return {
    selection,
    updateSelection,
    refresh,
    processing,
    validationResult,
    application,
    loading,
    saving,
    submitting,
    editable,
    error,
    message,
    save,
    submit,
  }
}
