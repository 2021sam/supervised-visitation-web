import type { Profile } from '../api/registration'
import type { PreferredLocation } from '../types/preferredLocation'

export function isUnanswered(value: unknown): boolean {
  return value == null ||
    (typeof value === 'string' && value.trim() === '')
}

export function profileSnapshot(
  values: Profile,
  locations: PreferredLocation[],
): string {
  return JSON.stringify({
    values: Object.fromEntries(
      Object.entries(values)
        .sort(([a], [b]) => a.localeCompare(b))
        .map(([key, value]) => [
          key,
          value == null ? '' : String(value),
        ]),
    ),
    locations: locations.map((location) =>
      Object.fromEntries(
        Object.entries(location)
          .sort(([a], [b]) => a.localeCompare(b)),
      ),
    ),
  })
}
