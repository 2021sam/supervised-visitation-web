import CourtLocationField from './CourtLocationField'
import IntakeSpecialField from '../intake/IntakeSpecialField'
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
  yesNoUnknownFields?: string[]
  checkboxFields?: string[]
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
  yesNoUnknownFields = [
    'substance_abuse',
    'alcohol_abuse',
    'mental_health',
    'substance_treatment',
    'substance_testing',
  ],
  checkboxFields = [],
  onChange,
}: Props) {
  return (
    <div className="inquiry-fields">
      {Object.entries(fields).map(([group, entries]) => {
        const visibleEntries = Object.entries(entries).filter(
          ([field]) => ![
            'report_agency',
            'report_date',
            'report_reference',
          ].includes(field) || values.previous_report === 'Yes'
        )

        const completed = visibleEntries.map(([field]) => field).filter(
          field => values[field]?.trim()
        ).length

        return (
          <details key={group}>
            <summary>
              <strong>{titles[group] || group}</strong>
              <span>
                {completed} / {visibleEntries.length}
              </span>
            </summary>

            <div className="inquiry-field-group">
              {group === 'Safety Screening & Mandatory Reporting' && (
                <p>
                  Professional Supervisors may be legally required
                  to report suspected child abuse or neglect.
                  If you suspect child abuse or neglect, you are
                  encouraged to report it directly to the
                  appropriate authorities.
                </p>
              )}

              {visibleEntries.map(([field, label]) => (
                ['court_state', 'court_county'].includes(field) ? (
                  <CourtLocationField
                    key={field}
                    field={field}
                    label={label}
                    values={values}
                    disabled={disabled}
                    onChange={onChange}
                  />
                ) :
                checkboxFields.includes(field) ||
                yesNoUnknownFields.includes(field) ? (
                  <IntakeSpecialField
                    key={field}
                    label={label}
                    value={values[field] || ''}
                    checkbox={checkboxFields.includes(field)}
                    disabled={disabled}
                    onChange={value => onChange(field, value)}
                  />
                ) :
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
                    'medical_conditions',
                    'allergies',
                    'medications',
                    'safety_notes',
                    'court_order_notes',
                    'transport_restrictions',
                    'other_restrictions',
                    'scheduling_details',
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
                          : [
                            'preferred_start_date',
                            'client_dob',
                            'court_order_date',
                            'report_date',
                          ].includes(field)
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
