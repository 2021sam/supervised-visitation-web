interface Props {
  label: string
  value: string
  checkbox: boolean
  disabled: boolean
  onChange: (value: string) => void
}

export default function IntakeSpecialField({
  label,
  value,
  checkbox,
  disabled,
  onChange,
}: Props) {
  if (checkbox) {
    return (
      <label className="inquiry-checkbox">
        <input
          type="checkbox"
          checked={value === 'Yes'}
          disabled={disabled}
          onChange={event =>
            onChange(event.target.checked ? 'Yes' : '')
          }
        />
        <span>{label}</span>
      </label>
    )
  }

  return (
    <label>
      <span>{label}</span>
      <select
        value={value}
        disabled={disabled}
        onChange={event => onChange(event.target.value)}
      >
        <option value="">Select...</option>
        <option value="Yes">Yes</option>
        <option value="No">No</option>
        <option value="Unknown">Unknown</option>
      </select>
    </label>
  )
}
