import './ProfessionalVerification.css'

export type VerificationPath = '' | 'yes' | 'no' | 'unsure'

export interface VerificationSelection {
  courtListed: VerificationPath
  courtDirectoryUrl: string
}

interface Props {
  value: VerificationSelection
  stateCode: string
  disabled?: boolean
  onChange: (value: VerificationSelection) => void
}

export default function ProfessionalVerification({
  value,
  stateCode,
  disabled = false,
  onChange,
}: Props) {
  const options = [
    {
      value: 'yes',
      label: 'Yes',
      description: 'Expedited verification',
    },
    {
      value: 'no',
      label: 'No',
      description: 'Professional credential review',
    },
    {
      value: 'unsure',
      label: "I'm not sure",
      description: 'We can assist with verification',
    },
  ] as const

  return (
    <fieldset className="professional-verification" disabled={disabled}>
      <legend>Professional Verification</legend>

      <h2>Join Our Exclusive Professional Directory</h2>

      <p>
        SupervisedVisitProviders.com is more than just a directory.
        Our exclusive directory is designed to connect families
        with credential-verified professional supervised
        visitation providers.
      </p>

      <p>
        To be included in our exclusive directory, you must
        successfully complete our professional verification
        process.
      </p>

      <p className="verification-question">
        Are you currently listed in an official court's
        supervised visitation provider directory?
      </p>

      <div className="verification-options">
        {options.map((option) => (
          <label
            key={option.value}
            className="verification-option"
          >
            <input
              type="radio"
              name="court-listed"
              value={option.value}
              checked={value.courtListed === option.value}
              onChange={() => onChange({
                courtListed: option.value,
                courtDirectoryUrl: '',
              })}
            />

            <span>
              <strong>{option.label}</strong>
              <small>{option.description}</small>
            </span>
          </label>
        ))}
      </div>

      {value.courtListed === 'yes' && (
        <div className="verification-details">
          <h3>Expedited Verification</h3>

          <label>
            Official court directory link (optional)
            <input
              type="url"
              placeholder="https://"
              value={value.courtDirectoryUrl}
              onChange={(event) => onChange({
                ...value,
                courtDirectoryUrl: event.target.value,
              })}
            />
          </label>

          <small>
            Providing a direct link to the official court
            directory containing your listing may expedite
            your approval.
          </small>
        </div>
      )}

      {value.courtListed === 'no' && (
        <div className="verification-details">
          <h3>Professional Credential Review</h3>

          <p>
            You may qualify for inclusion through our
            professional credential review process.
          </p>

          {stateCode === 'CA' ? (
            <>
              <p>
                Please prepare the following documents
                for verification:
              </p>

              <ul>
                <li>
                  FL-324(P) or an equivalent professional
                  qualifications declaration
                </li>
                <li>TrustLine registration approval letter</li>
                <li>Mandated reporter training certificate</li>
                <li>
                  24-hour professional supervised visitation
                  training certificate
                </li>
                <li>Government-issued photo identification</li>
              </ul>

              <small>
                Do not submit confidential court case records
                or documents containing client or child
                information.
              </small>
            </>
          ) : (
            <p>
              Credential requirements depend on the state
              in which you provide services. Your application
              will require individual review.
            </p>
          )}
        </div>
      )}

      {value.courtListed === 'unsure' && (
        <div className="verification-details">
          <h3>Verification Assistance</h3>

          <p>
            You may continue your registration.
            We can assist in determining the appropriate
            verification pathway for your professional listing.
          </p>
        </div>
      )}

      <div className="verification-benefits">
        <span>✓ Free registration</span>
        <span>✓ Free professional listing upon approval</span>
        <span>✓ Private credential review</span>
      </div>
    </fieldset>
  )
}
