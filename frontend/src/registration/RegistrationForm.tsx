import { fetchCourtMatch } from '../api/verification'
import type { CourtMatch } from '../api/verification'
import VerificationDecision from './VerificationDecision'
import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import {
  fetchProfile,
  saveProfile,
} from '../api/registration'
import type { Profile, ProfileValue } from '../api/registration'
import {
  requiredFields,
  preferredFields,
  booleanFields,
} from './fields'
import { fetchCounties } from '../api/counties'
import { fetchStates } from '../api/states'
import type { State } from '../types/state'
import type { County } from '../types/county'
import ProfilePhoto from './ProfilePhoto'
import PreferredLocations from './PreferredLocations'
import type { PreferredLocation } from '../types/preferredLocation'
import PublicationActions from './PublicationActions'
import ContactVisibility from './ContactVisibility'
import { changePublication } from '../api/registration'
import type { PublicationAction } from '../api/registration'
import CredentialDocuments from './CredentialDocuments'
import { useVerification } from './useVerification'
import { isUnanswered, profileSnapshot } from './profileSnapshot'
import './RegistrationForm.css'

export default function RegistrationForm() {
  const [values, setValues] = useState<Profile>({})
  const verification = useVerification()
  const [credentialsOpen, setCredentialsOpen] = useState(false)
  const [courtMatch, setCourtMatch] = useState<CourtMatch | null>(null)
  const [courtMatchError, setCourtMatchError] = useState('')
  const [locations, setLocations] = useState<PreferredLocation[]>([])
  const [counties, setCounties] = useState<County[]>([])
  const [states, setStates] = useState<State[]>([])
  const [photo, setPhoto] = useState<string | null>(null)
  const [profileSaved, setProfileSaved] = useState(false)
  const [profileStatus, setProfileStatus] = useState('hidden')
  const [agreementAccepted, setAgreementAccepted] = useState(false)
  const [savedSnapshot, setSavedSnapshot] = useState('')
  const [saveFailed, setSaveFailed] = useState(false)

  const currentSnapshot = profileSnapshot(values, locations)
  const dirty = currentSnapshot !== savedSnapshot
  const canSave = !profileSaved || dirty || saveFailed
  const [accountEmail, setAccountEmail] = useState('')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  useEffect(() => {
    let active = true

    fetchStates()
      .then((data) => {
        if (active) setStates(data.states)
      })
      .catch((err: Error) => {
        if (active) setError(err.message)
      })

    fetchProfile()
      .then((data) => {
        if (!active) return

        const source = (data.profile ?? {}) as Profile
        const initial: Profile = {}

        for (const [field] of [
          ...requiredFields,
          ...preferredFields,
          ...booleanFields,
        ]) {
          initial[field] = source[field] ?? null
        }

        for (const field of [
          'provider_type',
          'business_name',
          'additional_info',
          'price_per_mile',
          'hourly_rate',
          'driving_hourly_rate',
          'calendar_visibility',
        ]) {
          initial[field] = source[field] ?? null
        }

        for (const field of [
          'price_per_mile',
          'hourly_rate',
          'driving_hourly_rate',
        ]) {
          initial[field] = initial[field] == null
            ? null
            : Number(initial[field]) / 1000
        }

        initial.state_code = source.state_code || 'CA'
        initial.county = source.county ?? null
        initial.service_counties = source.service_counties ?? null
        initial.calendar_visibility ??= 'public'

        setValues(initial)
        setLocations(data.profile?.preferred_locations ?? [])
        setSavedSnapshot(profileSnapshot(
          initial,
          data.profile?.preferred_locations ?? [],
        ))
        setPhoto(
          typeof data.profile?.profile_photo === 'string'
            ? data.profile.profile_photo
            : null
        )
        setProfileSaved(data.profile !== null)
        setProfileStatus(String(data.profile?.status ?? 'hidden'))
        setAccountEmail(data.account_email)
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
    if (!profileSaved || dirty || busy || loading) return

    let active = true

    setCourtMatch(null)
    setCourtMatchError('')

    fetchCourtMatch()
      .then(result => {
        if (active) setCourtMatch(result)
      })
      .catch((err: Error) => {
        if (active) setCourtMatchError(err.message)
      })

    return () => { active = false }
  }, [profileSaved, savedSnapshot, dirty, busy, loading])

  const stateCode = String(values.state_code ?? '')

  useEffect(() => {
    let active = true

    if (stateCode) {
      fetchCounties(stateCode)
        .then((data) => {
          if (active) setCounties(data.counties)
        })
        .catch((err: Error) => {
          if (active) setError(err.message)
        })
    }

    return () => { active = false }
  }, [stateCode])

  const selectedCounties = [...new Set([
    String(values.county ?? ''),
    ...String(values.service_counties ?? '').split(','),
  ].map((name) => name.trim()).filter(Boolean))]

  useEffect(() => {
    if (
      !profileSaved || dirty || busy ||
      verification.loading || verification.saving ||
      !verification.editable ||
      (verification.application &&
        verification.application.status !== 'draft') ||
      courtMatch?.status !== 'exact_match' ||
      !courtMatch.source_url
    ) return

    void verification.save(stateCode, {
      courtListed: 'yes',
      courtDirectoryUrl: courtMatch.source_url,
    })
  }, [
    courtMatch,
    profileSaved,
    dirty,
    busy,
    verification.loading,
    verification.application,
    stateCode,
  ])

  function update(field: string, value: ProfileValue) {
    setValues((previous) => ({
      ...previous,
      [field]: value,
    }))
    setMessage('')
  }

  async function handleSave(event: FormEvent) {
    event.preventDefault()

    if (!canSave || busy || verification.submitting) return

    if (!selectedCounties.length) {
      setSaveFailed(true)
      setError('Please select at least one county.')
      return
    }

    setBusy(true)
    setError('')
    setMessage('')

    try {
      const payload = { ...values }

      for (const field of [
        'price_per_mile',
        'hourly_rate',
        'driving_hourly_rate',
      ]) {
        const value = values[field]

        payload[field] = value === null || value === ''
          ? null
          : Math.round(Number(value) * 1000)
      }

      const result = await saveProfile({
        ...payload,
        preferred_locations: locations,
      })
      setProfileSaved(true)
      setProfileStatus(String(result.profile?.status ?? 'hidden'))
      setSavedSnapshot(currentSnapshot)
      await verification.refresh()
      setSaveFailed(result.publication_success === false)


      if (result.publication_success === false) {
        setError(
          'Your changes were saved, but the directory could not be updated. Please save again to retry.'
        )
      }
    } catch (err) {
      setSaveFailed(true)
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  async function publish(action: PublicationAction) {
    if (action === 'delete' &&
        !window.confirm('Delete your account and remove your public listing? Historical agreements and records will be retained.')) return

    setBusy(true)
    setError('')
    setMessage('')

    try {
      const result = await changePublication(action)

      if (action === 'delete') {
        window.location.reload()
        return
      }
      setProfileStatus(String(result.profile?.status ?? profileStatus))
      setMessage({
        publish: 'Your profile has been published.',
        publish_with_contact: 'Your profile has been published with your selected contact information.',
        hide: 'Your profile has been unpublished.',
        delete: 'Your account has been deleted.',
      }[action])
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  function textField(
    field: string,
    label: string,
    required = false,
  ) {
    return (
      <label
        key={field}
        className={isUnanswered(values[field]) ? 'unanswered' : undefined}
      >
        {label}{required && ' *'}
        <input
          value={String(values[field] ?? '')}
          required={required}
          onChange={(event) =>
            update(field, event.target.value || null)
          }
        />
      </label>
    )
  }

  if (loading) return <p>Loading your profile...</p>

  if (!accountEmail) {
    return <p role="alert">{error}</p>
  }

  if (profileStatus === 'deleted') {
    return <p>Your account has been deleted.</p>
  }

  return (
    <form
      className="registration-form"
      onSubmit={handleSave}
      onInvalidCapture={(event) => {
        let section = (event.target as HTMLElement).closest("details")
        while (section) {
          section.open = true
          section = section.parentElement?.closest("details") ?? null
        }
      }}
    >
      <h2>Supervisor Profile</h2>

      <ProfilePhoto
        photo={photo}
        profileSaved={profileSaved}
        onChange={(nextPhoto, publicationFailed) => {
          setPhoto(nextPhoto)
          if (publicationFailed) {
            setSaveFailed(true)
            setError(
              'Your photo was saved, but the directory could not be updated. Retry Save to update the directory.'
            )
          }
        }}
      />

      <details className="registration-required" open>
        <summary>Required Information</summary>

        <label>
          Verified account email
          <input value={accountEmail} readOnly />
        </label>

        <label className={isUnanswered(values.provider_type) ? 'unanswered' : undefined}>
          Supervisor type *
          <select
            required
            value={String(values.provider_type ?? '')}
            onChange={(event) =>
              update('provider_type', event.target.value || null)
            }
          >
            <option value="">Select supervisor type</option>
            <option value="individual">Individual</option>
            <option value="agency">Agency</option>
          </select>
        </label>

        {requiredFields.map(([field, label]) =>
          textField(field, label, true)
        )}

        <label>
          Supervised Visitation Hourly Rate ($)
          <input
            type="number"
            min="0"
            step="1"
            placeholder="Contact for pricing"
            value={String(values.hourly_rate ?? '')}
            onChange={(event) =>
              update('hourly_rate', event.target.value || null)
            }
          />
        </label>

        <label className={isUnanswered(stateCode) ? 'unanswered' : undefined}>
          State *
          <select
            required
            value={stateCode}
            onChange={(event) => {
              setCounties([])
              update('state_code', event.target.value || null)
              update('county', null)
              update('service_counties', null)
            }}
          >
            <option value="">Select state</option>
            {states.map((state) => (
              <option
                key={state.state_code}
                value={state.state_code}
              >
                {state.state_name}
              </option>
            ))}
          </select>
        </label>

        <details className={!selectedCounties.length ? 'unanswered-counties' : undefined}>
          <summary>
            Counties served * ({selectedCounties.length} selected)
          </summary>

          <div className="registration-counties">
            {counties.map((county) => (
              <label
                key={county.geoid}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '8px',
                }}
              >
                <input
                  type="checkbox"
                  style={{ width: 'auto' }}
                  checked={selectedCounties.includes(county.county_name)}
                  onChange={(event) => {
                    const next = event.target.checked
                      ? [...selectedCounties, county.county_name]
                      : selectedCounties.filter(
                          (name) => name !== county.county_name
                        )

                    update('county', next[0] ?? null)
                    update('service_counties', next.join(', ') || null)
                  }}
                />
                {county.county_name}
              </label>
            ))}
          </div>
        </details>

        {values.provider_type === 'agency' &&
          textField('business_name', 'Business name', true)}
      </details>

      <details>
        <summary>Preferred information</summary>



        {preferredFields.map(([field, label]) =>
          textField(field, label)
        )}

        <PreferredLocations
          locations={locations}
          states={states}
          defaultState={stateCode}
          onChange={(next) => {
            setLocations(next)
            setMessage('')
          }}
        />

        <label>
          Calendar link visibility
          <select
            value={String(values.calendar_visibility ?? 'public')}
            onChange={(event) =>
              update('calendar_visibility', event.target.value)
            }
          >
            <option value="public">Public</option>
            <option value="verified">Verified users only</option>
            <option value="hidden">Hidden</option>
          </select>
        </label>

        <label className={isUnanswered(values.additional_info) ? 'unanswered' : undefined}>
          Additional information
          <textarea
            rows={4}
            value={String(values.additional_info ?? '')}
            onChange={(event) =>
              update('additional_info', event.target.value || null)
            }
          />
        </label>
      </details>

      <details>
        <summary>Travel charges</summary>

        {[
          ['price_per_mile', 'Price per mile ($)'],
          ['driving_hourly_rate', 'Driving hourly rate ($)'],
        ].map(([field, label]) => (
          <label
            key={field}
            className={isUnanswered(values[field]) ? 'unanswered' : undefined}
          >
            {label}
            <input
              type="number"
              min="0"
              step="0.001"
              value={String(values[field] ?? '')}
              onChange={(event) =>
                update(field, event.target.value || null)
              }
            />
          </label>
        ))}

        <small>
          Leave blank if unspecified. Enter 0 for no charge.
        </small>

        {[
          ['charges_roundtrip_mileage', 'Charge round-trip mileage'],
          ['charges_roundtrip_driving_time', 'Charge round-trip driving time'],
        ].map(([field, label]) => (
          <label
            key={field}
            className={isUnanswered(values[field]) ? 'unanswered' : undefined}
          >
            {label}
            <select
              value={String(values[field] ?? '')}
              onChange={(event) =>
                update(field, event.target.value === ''
                  ? null
                  : Number(event.target.value))
              }
            >
              <option value="">Not specified</option>
              <option value="1">Yes</option>
              <option value="0">No</option>
            </select>
          </label>
        ))}
      </details>

      <details>
        <summary>Services and contact preferences</summary>

        {booleanFields.filter(([field]) =>
          field !== 'charges_roundtrip_mileage' &&
          field !== 'charges_roundtrip_driving_time'
        ).map(([field, label]) => (
          <label
            key={field}
            className={isUnanswered(values[field]) ? 'unanswered' : undefined}
          >
            {label}
            <select
              value={String(values[field] ?? '')}
              onChange={(event) =>
                update(
                  field,
                  event.target.value === ''
                    ? null
                    : Number(event.target.value),
                )
              }
            >
              <option value="">Not specified</option>
              <option value="1">Yes</option>
              <option value="0">No</option>
            </select>
          </label>
        ))}
      </details>

      <button
        type="submit"
        className={`profile-save ${
          busy ? 'saving'
            : saveFailed ? 'failed'
            : canSave ? 'unsaved'
            : 'saved'
        }`}
        disabled={busy || verification.submitting || !canSave}
      >
        {busy ? 'Saving...'
          : saveFailed ? 'Retry Save'
          : canSave ? 'Save Profile'
          : '✓ Profile Saved'}
      </button>

      <hr className="listing-management-divider" />

      <h2>Manage Your Listing</h2>

      {profileSaved && (
        <>
          {dirty && (
            <p>Save your changes before updating your listing status.</p>
          )}

          <PublicationActions
            status={profileStatus}
            disabled={busy || dirty || verification.submitting}
            onAgreementChange={setAgreementAccepted}
          />
        </>
      )}


      <details>
        <summary>Professional Verification</summary>

        {courtMatchError && <p role="alert">{courtMatchError}</p>}

        {dirty ? (
          <p>Save Profile to reevaluate your credentials.</p>
        ) : verification.validationResult ? (
          <div role="status">
            <strong>
              {{
                processing: 'Processing court directory',
                validated: 'Court directory validated',
                rejected: 'Court directory validation rejected',
                unable_to_verify: 'Unable to verify court directory',
              }[verification.validationResult.status]}
            </strong>
            {verification.validationResult.reasons.map((reason, index) => (
              <p key={index}>{reason}</p>
            ))}
            <small>
              {new Date(
                verification.validationResult.timestamp
              ).toLocaleString()}
            </small>
          </div>
        ) : verification.processing &&
          !verification.application?.court_confirmed ? (
          <p role="status">Processing court directory link…</p>
        ) : verification.application?.court_confirmed ? (
          <p role="status">✓ Official court listing confirmed</p>
        ) : courtMatch?.status === 'exact_match' ? (
          <p role="status">Official court listing found.</p>
        ) : null}

        {!dirty && courtMatch?.status === 'candidates_found' && (
          <div>
            <p>Possible court directory matches:</p>
            {courtMatch.candidates.map(candidate => (
              <div key={candidate.supervisor_id}>
                <p>{candidate.name} — {candidate.county}</p>
                {candidate.reasons.map((reason, index) => (
                  <p key={index}>{reason}</p>
                ))}
              </div>
            ))}
          </div>
        )}

        {!dirty && !verification.processing &&
          !verification.validationResult &&
          !verification.application?.court_confirmed &&
          courtMatch?.status === 'not_found' && (
          <p>No matching court listing found.</p>
        )}

        {verification.loading ? (
          <p>Loading professional verification...</p>
        ) : (
          <>
            {profileSaved &&
              !dirty &&
              ((courtMatch &&
                courtMatch.status !== 'exact_match' &&
                verification.editable) ||
                verification.application?.court_directory_url) && (
                <fieldset disabled={verification.saving || busy}>
                  <legend>Professional Verification</legend>

                  <label>
                    Official court directory URL
                    <input
                      disabled={
                        !verification.editable &&
                        verification.application?.status !== 'pending'
                      }
                      type="url"
                      placeholder="https://"
                      value={verification.selection.courtDirectoryUrl}
                      onChange={event => verification.updateSelection({
                        courtListed: 'yes',
                        courtDirectoryUrl: event.target.value,
                      })}
                    />
                  </label>

                  <button
                    type="button"
                    disabled={
                      verification.saving ||
                      verification.submitting ||
                      (!verification.editable &&
                        verification.application?.status !== 'pending') ||
                      !verification.selection.courtDirectoryUrl.trim() ||
                      verification.selection.courtDirectoryUrl.trim() ===
                        verification.application?.court_directory_url
                    }
                    onClick={() => void verification.save(stateCode)}
                  >
                    Save URL
                  </button>

                  <button
                    disabled={!verification.editable}
                    type="button"
                    onClick={() => {
                      const next = {
                        courtListed: 'no' as const,
                        courtDirectoryUrl: '',
                      }
                      setCredentialsOpen(true)
                      verification.updateSelection(next)
                      void verification.save(stateCode, next)
                    }}
                  >
                    Provide Credential Documents
                  </button>
                </fieldset>
              )}

            {verification.application && (
              <p>
                Verification status:{' '}
                {verification.application.status.replaceAll('_', ' ')}
              </p>
            )}

            {verification.application &&
              verification.application.state_code !== stateCode && (
                <p role="alert">
                  Your verification state differs from your
                  selected registration state.
                </p>
              )}

            {verification.message && (
              <p role="status">{verification.message}</p>
            )}

            {verification.error && (
              <p role="alert">{verification.error}</p>
            )}
          </>
        )}

        {credentialsOpen &&
          !verification.loading &&
          verification.selection.courtListed === 'no' &&
          verification.application?.court_listed === 'no' &&
          verification.application.state_code === 'CA' &&
          stateCode === 'CA' && (
            <CredentialDocuments
              onClose={() => setCredentialsOpen(false)}
              disabled={
                !verification.editable ||
                verification.saving ||
                verification.submitting ||
                busy
              }
            />
          )}

        {profileSaved &&
          verification.application &&
          verification.editable &&
          (verification.application.court_listed !== 'no' ||
            credentialsOpen) && (
            <fieldset>
              <legend>Submit for Professional Verification</legend>

              <p>
                Submit your application for professional review
                once your profile and verification requirements
                are complete.
              </p>

              {dirty && (
                <p>Save your profile changes before submitting.</p>
              )}

              <button
                type="button"
                disabled={
                  busy ||
                  dirty ||
                  verification.loading ||
                  verification.saving ||
                  verification.submitting ||
                  verification.application.state_code !== stateCode ||
                  verification.application.court_listed !==
                    verification.selection.courtListed ||
                  (verification.application.court_directory_url ?? '') !==
                    verification.selection.courtDirectoryUrl.trim()
                }
                onClick={() => verification.submit(stateCode)}
              >
                {verification.submitting
                  ? 'Submitting application...'
                  : 'Submit for Professional Verification'}
              </button>

              <p>
                Submission does not constitute professional approval.
              </p>
            </fieldset>
          )}

        <VerificationDecision
          application={verification.application}
        />

        {verification.application?.status === 'pending' && (
          <fieldset>
            <legend>Professional Verification</legend>
            <p role="status">
              Your application is pending professional review.
            </p>
            <p>
              We will contact you if additional information
              is required.
            </p>
          </fieldset>
        )}
      </details>
      {profileSaved && profileStatus === 'active' && verification.application?.status === 'approved' && (
        <ContactVisibility profileStatus={profileStatus} />
      )}

      {profileSaved && (
        <>
          {profileStatus !== 'active' && (
            <button
              type="button"
              className="publication-button"
              disabled={busy || dirty || verification.submitting || !agreementAccepted}
              onClick={() => publish('publish')}
            >
              Publish Profile
            </button>
          )}

          {profileStatus === 'active' && (
            <button
              type="button"
              className="publication-button"
              disabled={busy || dirty || verification.submitting}
              onClick={() => publish('hide')}
            >
              Unpublish Profile
            </button>
          )}

          <hr className="listing-management-divider" />

          <button
            type="button"
            className="publication-button delete-button"
            disabled={busy || dirty || verification.submitting}
            onClick={() => publish('delete')}
          >
            Delete Account
          </button>
        </>
      )}

      {message && <p role="status">{message}</p>}
      {error && <p role="alert">{error}</p>}
    </form>
  )
}
