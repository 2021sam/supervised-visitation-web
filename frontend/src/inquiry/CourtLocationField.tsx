import { useEffect, useState } from 'react'
import { fetchStates } from '../api/states'
import { fetchCounties } from '../api/counties'
import type { State } from '../types/state'
import type { County } from '../types/county'
import type { InquiryValues } from '../api/inquiry'

interface Props {
  field: string
  label: string
  values: InquiryValues
  disabled: boolean
  onChange: (field: string, value: string) => void
}

export default function CourtLocationField({
  field,
  label,
  values,
  disabled,
  onChange,
}: Props) {
  const [states, setStates] = useState<State[]>([])
  const [counties, setCounties] = useState<County[]>([])
  const [loadedState, setLoadedState] = useState('')
  const [error, setError] = useState('')

  const stateCode = states.find(state =>
    state.state_name === values.court_state ||
    state.state_code === values.court_state
  )?.state_code || ''

  useEffect(() => {
    let active = true

    fetchStates()
      .then(data => {
        if (active) setStates(data.states)
      })
      .catch(() => {
        if (active) setError('Unable to load states.')
      })

    return () => { active = false }
  }, [])

  useEffect(() => {
    let active = true
    setCounties([])

    if (field === 'court_county' && stateCode) {
      fetchCounties(stateCode)
        .then(data => {
          if (active) {
            setCounties(data.counties)
            setLoadedState(stateCode)
            setError('')
          }
        })
        .catch(() => {
          if (active) setError('Unable to load counties.')
        })
    }

    return () => { active = false }
  }, [field, stateCode])

  const value = values[field] || ''

  const options = field === 'court_state'
    ? states.map(state => state.state_name)
    : loadedState === stateCode
      ? counties.map(county => county.county_name)
      : []

  const choices = [...new Set([
    ...options,
    ...(value ? [value] : []),
  ])]

  return (
    <label>
      <span>{label}</span>
      <select
        value={value}
        disabled={
          disabled ||
          (field === 'court_county' &&
            (!stateCode || loadedState !== stateCode))
        }
        onChange={event => {
          const next = event.target.value
          onChange(field, next)

          if (field === 'court_state' && next !== value) {
            onChange('court_county', '')
          }
        }}
      >
        <option value="">Select if known...</option>
        {choices.map(choice => (
          <option key={choice} value={choice}>
            {choice}
          </option>
        ))}
      </select>
      {error && <small role="alert">{error}</small>}
    </label>
  )
}
