import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import ProfilePage from './registration/ProfilePage'
import AdminPage from './administration/AdminPage'
import LegalPage from './legal/LegalPage'
import LegalFooter from './legal/LegalFooter'
import InquiryPage from './inquiry/InquiryPage'
import IntakePage from './intake/IntakePage'

const pathname = window.location.pathname
const isAdmin = pathname === '/admin'

const pageTitles: Record<string, string> = {
  '/': 'Find a Supervisor',
  '/profile': 'Supervisor Profile',
  '/inquiry': 'Visitation Inquiry',
  '/intake': 'Visitation Intake',
  '/admin': 'Administration',
}

const pageTitle = pathname.startsWith('/legal/')
  ? pathname.split('/').pop()?.split('-')
      .map(word => word.charAt(0).toUpperCase() + word.slice(1))
      .join(' ')
  : pageTitles[pathname] || 'Find a Supervisor'

document.title = `SVD – ${pageTitle}`

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    {isAdmin
      ? <AdminPage />
      : pathname === '/profile'
        ? <ProfilePage />
        : pathname === '/inquiry'
          ? <InquiryPage />
          : pathname === '/intake'
          ? <IntakePage />
          : pathname.startsWith('/legal/')
          ? <LegalPage />
          : <App />}
    {!isAdmin && <LegalFooter />}
  </StrictMode>,
)
