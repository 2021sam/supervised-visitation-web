import type { InquiryValues } from '../api/inquiry'

interface Props {
  field: string
  label: string
  values: InquiryValues
  disabled: boolean
  onChange: (field: string, value: string) => void
}

const services = [
  'In-person supervised visitation',
  'Supervised exchange',
  'Virtual supervised visitation',
  'Transportation',
  'Other',
  'Unsure — need guidance',
]

export default function InquirySpecialFields({
  field,
  label,
  values,
  disabled,
  onChange,
}: Props) {
  if (field === 'service_requested') {
    const selected = (values[field] || '')
      .split(',').map(value => value.trim()).filter(Boolean)

    const options = [...new Set([...services, ...selected])]

    return (
      <fieldset className="inquiry-special-field">
        <legend>{label}</legend>
        <small>Select all that apply.</small>

        {options.map(service => (
          <label className="inquiry-checkbox" key={service}>
            <input
              type="checkbox"
              checked={selected.includes(service)}
              disabled={disabled}
              onChange={event => {
                const next = event.target.checked
                  ? [...selected, service]
                  : selected.filter(value => value !== service)

                onChange(field, next.join(', '))
              }}
            />
            <span>{service}</span>
          </label>
        ))}
      </fieldset>
    )
  }

  if (field === 'number_of_children') {
    return (
      <label>
        <span>{label}</span>
        <input
          type="number"
          min={1}
          max={50}
          step={1}
          value={values[field] || ''}
          disabled={disabled}
          onChange={event => {
            const value = event.target.value
            if (value && (
              !Number.isInteger(Number(value)) ||
              Number(value) < 1 ||
              Number(value) > 50
            )) return

            onChange(field, value)

            if (value) {
              const ages = (values.children_ages || '').split(',')
              if (ages.length > Number(value)) {
                onChange('children_ages',
                  ages.slice(0, Number(value)).join(','))
              }
            }
          }}
        />
      </label>
    )
  }

  const count = Number(values.number_of_children)
  const validCount = Number.isInteger(count) &&
    count > 0 && count <= 50

  const ages = (values.children_ages || '')
    .split(',').map(value => value.trim())

  return (
    <fieldset className="inquiry-special-field">
      <legend>{label}</legend>

      {!validCount ? (
        <label>
          <span>Enter ages, separated by commas</span>
          <input
            value={values[field] || ''}
            disabled={disabled}
            placeholder="5 years, 7 years, 6 months"
            maxLength={2000}
            onChange={event =>
              onChange(field, event.target.value)
            }
          />
        </label>
      ) : Array.from({ length: count }, (_, index) => (
        <label key={index}>
          <span>Child {index + 1} — Age</span>
          <input
            value={ages[index] || ''}
            disabled={disabled}
            placeholder="e.g. 5 years or 6 months"
            maxLength={30}
            onChange={event => {
              const next = Array.from(
                { length: count },
                (_, i) => ages[i] || ''
              )

              next[index] = event.target.value.replace(/,/g, '')
              onChange(field,
                next.every(value => !value.trim())
                  ? ''
                  : next.join(', ')
              )
            }}
          />
        </label>
      ))}

      <small>Do not include names or dates of birth.</small>
    </fieldset>
  )
}
