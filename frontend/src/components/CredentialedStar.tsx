interface Props {
  credentialed?: boolean
}

export default function CredentialedStar({ credentialed }: Props) {
  if (credentialed !== true) {
    return null
  }

  return (
    <svg
      width="18"
      height="18"
      viewBox="0 0 24 24"
      fill="#eab308"
      stroke="#ca8a04"
      strokeWidth="1"
      role="img"
      aria-label="Credentials Verified by SVD — Not a guarantee of safety or conduct"
      style={{
        marginLeft: '6px',
        verticalAlign: 'middle',
        display: 'inline-block',
      }}
    >
      <title>Credentials Verified by SVD — Not a guarantee of safety or conduct</title>
      <path d="M12 2L15 8.3L22 9.3L17 14.2L18.2 21L12 17.7L5.8 21L7 14.2L2 9.3L9 8.3Z" />
    </svg>
  )
}
