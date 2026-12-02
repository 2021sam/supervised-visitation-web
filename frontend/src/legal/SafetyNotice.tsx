import './Legal.css'

export default function SafetyNotice() {
  return (
    <aside className="legal-safety-notice" aria-label="Important safety information">
      <strong>Important Safety Notice</strong>
      <p>
        Directory listings and credential verification do not guarantee
        safety, qualifications, reliability, or future conduct.
        Independently verify every supervisor and consult your attorney
        before hiring or making payments. Protect your personal and
        financial information.
      </p>
      <a href="/legal/safety">Safety Guidelines</a>
      {' · '}
      <a href="/legal/verification">Verification and Safety Disclaimer</a>
    </aside>
  )
}
