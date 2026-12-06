import { useEffect, useRef } from 'react'
import './InquirySuccessAnimation.css'

export default function InquirySuccessAnimation() {
  const panel = useRef<HTMLElement>(null)

  useEffect(() => {
    const reduced = window.matchMedia(
      '(prefers-reduced-motion: reduce)'
    ).matches

    panel.current?.scrollIntoView({
      behavior: reduced ? 'instant' : 'smooth',
      block: 'center',
    })
  }, [])

  return (
    <section ref={panel} className="inquiry-success">
      <svg
        viewBox="0 0 340 170"
        className="inquiry-delivery-scene"
        aria-hidden="true"
      >
        <g transform="translate(260 65)">
          <rect x="23" y="58" width="8" height="48"
            rx="2" fill="#94a3b8" />
          <rect x="25" y="3" width="45" height="55"
            rx="4" fill="#94a3b8" />
          <path d="M0 58 V24 A25 25 0 0 1 50 24 V58Z"
            fill="#475569" />
          <rect x="10" y="26" width="30" height="5"
            rx="2" fill="#1e293b" />
          <path d="M61 31 V-8 H78 V4 H61"
            stroke="#ef4444" strokeWidth="5" fill="#ef4444" />
        </g>

        <g className="inquiry-flying-bird">
          <path d="M-21 0 L-43 -13 L-37 8Z"
            fill="#2563eb" />
          <ellipse rx="29" ry="18" fill="#60a5fa" />
          <circle cx="22" cy="-15" r="17" fill="#60a5fa" />
          <circle cx="28" cy="-19" r="3" fill="#172554" />
          <path d="M37 -15 L50 -9 L36 -5Z"
            fill="#f59e0b" />

          <g className="inquiry-bird-wing">
            <path d="M-3 2 Q-35 -47 -40 -18 Q-29 12 -3 2"
              fill="#2563eb" />
          </g>

          <g transform="translate(18 9) rotate(-8)">
            <rect width="37" height="25" rx="3"
              fill="white" stroke="#94a3b8" />
            <path d="M1 2 L18.5 14 L36 2"
              fill="none" stroke="#64748b" strokeWidth="1.5" />
          </g>
        </g>

        <g transform="translate(165 75)">
          <g className="inquiry-delivery-check">
            <circle r="32" fill="#16a34a" />
            <path d="M-13 0 L-4 10 L15 -12"
              fill="none" stroke="white" strokeWidth="6"
              strokeLinecap="round" strokeLinejoin="round" />
          </g>
        </g>
      </svg>

      <div role="status">
        <h2>Your inquiry is on its way! 🐦</h2>
        <p>Your information has been sent to the Supervisor.</p>
        <p>We hope you find the support you need.</p>
        <p>Your inquiry is saved for future use.</p>
      </div>

      <a className="inquiry-return-directory" href="/">
        Return to Directory
      </a>
    </section>
  )
}
