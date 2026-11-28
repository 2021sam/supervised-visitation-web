import type { PreferredLocation } from '../types/preferredLocation'
import type { State } from '../types/state'

interface Props {
  locations: PreferredLocation[]
  states: State[]
  defaultState: string
  onChange: (locations: PreferredLocation[]) => void
}

const textFields = [
  ['location_name', 'Location name'],
  ['address', 'Street address'],
  ['city', 'City'],
  ['zip_code', 'ZIP code'],
] as const

export default function PreferredLocations({
  locations,
  states,
  defaultState,
  onChange,
}: Props) {
  function update(
    index: number,
    changes: Partial<PreferredLocation>,
  ) {
    onChange(locations.map((location, i) =>
      i === index ? { ...location, ...changes } : location
    ))
  }

  function addLocation() {
    onChange([
      ...locations,
      {
        location_name: '',
        address: '',
        city: '',
        state_code: defaultState,
        zip_code: '',
        location_type: 'indoor',
        location_fee: 0,
      },
    ])
  }

  function removeLocation(index: number) {
    onChange(locations.filter((_, i) => i !== index))
  }

  return (
    <details>
      <summary>
        Preferred visitation locations ({locations.length})
      </summary>

      <p>
        List public locations where you prefer to supervise visits.
        These locations and their fees will appear in your public listing.
      </p>

      {locations.map((location, index) => (
        <details
          key={index}
          open={!location.location_name}
        >
          <summary>
            {location.location_name || `New location ${index + 1}`}
          </summary>

          {textFields.map(([field, label]) => (
            <label key={field}>
              {label} *
              <input
                required
                value={location[field]}
                pattern={field === 'zip_code' ? '[0-9]{5}' : undefined}
                onChange={(event) =>
                  update(index, { [field]: event.target.value })
                }
              />
            </label>
          ))}

          <label>
            State *
            <select
              required
              value={location.state_code}
              onChange={(event) =>
                update(index, { state_code: event.target.value })
              }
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

          <label>
            Location type
            <select
              value={location.location_type}
              onChange={(event) =>
                update(index, {
                  location_type: event.target.value as
                    PreferredLocation['location_type'],
                })
              }
            >
              <option value="indoor">Indoor</option>
              <option value="outdoor">Outdoor</option>
              <option value="both">Indoor and outdoor</option>
            </select>
          </label>

          <label>
            Additional location fee per visit ($)
            <input
              type="number"
              min="0"
              step="0.01"
              disabled={location.location_fee === null}
              value={location.location_fee == null
                ? ''
                : location.location_fee / 1000}
              onChange={(event) =>
                update(index, {
                  location_fee: event.target.value === ''
                    ? 0
                    : Math.round(Number(event.target.value) * 1000),
                })
              }
            />
          </label>

          <label>
            <input
              type="checkbox"
              checked={location.location_fee === null}
              onChange={(event) =>
                update(index, {
                  location_fee: event.target.checked ? null : 0,
                })
              }
            />
            Contact for pricing
          </label>

          <small>
            Defaults to $0.00 (no additional location charge).
          </small>

          <p>
            <button
              type="button"
              onClick={() => removeLocation(index)}
            >
              Remove location
            </button>
          </p>
        </details>
      ))}

      <button type="button" onClick={addLocation}>
        + Add preferred location
      </button>
    </details>
  )
}
