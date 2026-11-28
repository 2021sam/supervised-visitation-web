import type { PreferredLocation } from '../types/preferredLocation'

interface Props {
  locations: PreferredLocation[]
}

const locationTypes = {
  indoor: 'Indoor',
  outdoor: 'Outdoor',
  both: 'Indoor and outdoor',
}

function formatFee(fee: number | null) {
  if (fee === null) return 'Contact for pricing'
  if (fee === 0) return '$0.00'
  return `$${(fee / 1000).toFixed(3).replace(/(\.\d{2})0$/, '$1')}`
}

function formatAddress(location: PreferredLocation) {
  const address = location.address?.trim() ?? ''
  const locality = `${location.city}, ${location.state_code} ${location.zip_code}`
  if (address.toLowerCase().includes(locality.toLowerCase())) {
    return address
  }
  return [address, locality].filter(Boolean).join(', ')
}

export default function PublishedPreferredLocations({
  locations,
}: Props) {
  if (!locations.length) return null

  return (
    <div className="published-locations">
      <strong>
        Priced / Preferred Locations ({locations.length})
      </strong>

      <table className="published-locations-table">
        <thead>
          <tr>
            <th scope="col">Location</th>
            <th scope="col">Address</th>
            <th scope="col">Type</th>
            <th scope="col">Fee per visit</th>
          </tr>
        </thead>
        <tbody>
          {locations.map((location, index) => (
            <tr key={index}>
              <td>{location.location_name}</td>
              <td>
                <a
                  className="contact-link"
                  href={`https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(formatAddress(location))}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  title="View location on Google Maps"
                >
                  {formatAddress(location)}
                </a>
              </td>
              <td>{locationTypes[location.location_type]}</td>
              <td>{formatFee(location.location_fee)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
