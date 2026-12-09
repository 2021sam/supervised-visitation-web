interface Props {
  checked: boolean
  disabled: boolean
  onChange: (checked: boolean) => void
}

export default function InquiryConsent({
  checked,
  disabled,
  onChange,
}: Props) {
  return (
    <label className="inquiry-consent">
      <input
        type="checkbox"
        checked={checked}
        disabled={disabled}
        onChange={(event) =>
          onChange(event.target.checked)
        }
      />

      <span>
        I have read the privacy warning and
        mandatory reporting notice and
        authorize SVD to email all completed
        inquiry information, including my
        verified email address, directly to
        the selected Supervisor.
      </span>
    </label>
  )
}
