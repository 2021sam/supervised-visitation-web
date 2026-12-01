import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import ProfilePage from './registration/ProfilePage'
import AdminPage from './administration/AdminPage'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    {window.location.pathname === '/admin'
      ? <AdminPage />
      : window.location.pathname === '/profile'
        ? <ProfilePage />
        : <App />}
  </StrictMode>,
)
