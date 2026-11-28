interface Props {
  count: number
  open: boolean
  onToggle: () => void
}

export default function ProviderLocationsToggle({
  count,
  open,
  onToggle,
}: Props) {
  if (!count) return <span>—</span>

  return (
    <button
      type="button"
      className="provider-locations-toggle"
      aria-expanded={open}
      aria-label={open
        ? 'Close priced / preferred locations'
        : 'Open priced / preferred locations'}
      title="Priced / Preferred Locations"
      onClick={onToggle}
    >
      <svg
        width="18"
        height="18"
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.6"
        aria-hidden="true"
      >
        <path d="M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 1 1 16 0Z" />
        <circle cx="12" cy="10" r="3" />
      </svg>
      <span className="expand-triangle" aria-hidden="true" />
    </button>
  )
}
