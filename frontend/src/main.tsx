import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import ProfilePage from './registration/ProfilePage'
import AdminPage from './administration/AdminPage'
import LegalPage from './legal/LegalPage'
import LegalFooter from './legal/LegalFooter'
import InquiryPage from './inquiry/InquiryPage'

const pathname = window.location.pathname
const isAdmin = pathname === '/admin'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    {isAdmin
      ? <AdminPage />
      : pathname === '/profile'
        ? <ProfilePage />
        : pathname === '/inquiry'
          ? <InquiryPage />
          : pathname.startsWith('/legal/')
          ? <LegalPage />
          : <App />}
    {!isAdmin && <LegalFooter />}
  </StrictMode>,
)
