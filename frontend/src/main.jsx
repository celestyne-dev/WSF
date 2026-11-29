// Must run before any React render replaces the server's prerender.
import { captureFirstPaintSnapshot } from './utils/firstPaintSnapshot'
import { captureFragmentSecret } from './utils/sensitivePaths'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './fonts.css'
import './index.css'
import App from './App.jsx'
import ErrorBoundary from './components/ErrorBoundary.jsx'

captureFirstPaintSnapshot()
captureFragmentSecret()

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <ErrorBoundary>
      <App />
    </ErrorBoundary>
  </StrictMode>,
)
