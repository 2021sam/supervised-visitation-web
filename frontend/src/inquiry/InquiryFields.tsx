import './InquiryFields.css'
import InquirySpecialFields from './InquirySpecialFields'
import type {
  InquiryFields as FieldGroups,
  InquiryValues,
} from '../api/inquiry'

interface Props {
  fields: FieldGroups
  values: InquiryValues
  disabled: boolean
  onChange: (field: string, value: string) => void
}

const titles: Record<string, string> = {
  requester: 'Your Information',
  custodial_parent: 'Custodial Parent',
  noncustodial_parent: 'Noncustodial Parent',
  children: 'Children',
  court_information: 'Court Information',
  services: 'Requested Services',
  scheduling: 'Scheduling Preferences',
  safety: 'Safety and Restrictions',
  payment: 'Payment Responsibility',
  additional_information: 'Additional Information',
}

export default function InquiryFields({
  fields,
  values,
  disabled,
  onChange,
}: Props) {
  return (
    <div className="inquiry-fields">
      {Object.entries(fields).map(([group, entries]) => {
        const completed = Object.keys(entries).filter(
          field => values[field]?.trim()
        ).length

        return (
          <details key={group}>
            <summary>
              <strong>{titles[group] || group}</strong>
              <span>
                {completed} / {Object.keys(entries).length}
              </span>
            </summary>

            <div className="inquiry-field-group">
              {Object.entries(entries).map(([field, label]) => (
                ['service_requested', 'number_of_children',
                  'children_ages'].includes(field) ? (
                  <InquirySpecialFields
                    key={field}
                    field={field}
                    label={label}
                    values={values}
                    disabled={disabled}
                    onChange={onChange}
                  />
                ) : (
                <label key={field}>
                  <span>{label}</span>

                  {[
                    'additional_information',
                    'court_restrictions',
                    'special_needs',
                  ].includes(field) ? (
                    <textarea
                      value={values[field] || ''}
                      disabled={disabled}
                      maxLength={2000}
                      rows={3}
                      onChange={event =>
                        onChange(field, event.target.value)
                      }
                    />
                  ) : (
                    <input
                      type={
                        field === 'requester_phone'
                          ? 'tel'
                          : field === 'preferred_start_date'
                            ? 'date'
                            : 'text'
                      }
                      value={values[field] || ''}
                      disabled={disabled}
                      maxLength={2000}
                      onChange={event =>
                        onChange(field, event.target.value)
                      }
                    />
                  )}
                </label>
                )
              ))}
            </div>
          </details>
        )
      })}
    </div>
  )
}
