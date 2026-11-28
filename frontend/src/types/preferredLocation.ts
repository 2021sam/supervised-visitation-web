export interface PreferredLocation {
  location_name: string
  address: string
  city: string
  state_code: string
  zip_code: string
  location_type: 'indoor' | 'outdoor' | 'both'
  location_fee: number | null
}
