import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import AuthGate from './auth/AuthGate.tsx'
import { reloadWhenSignedOut } from './auth/api.ts'
import ErrorState from './mascot/ErrorState.tsx'
import ErrorBoundary from './shell/ErrorBoundary.tsx'

reloadWhenSignedOut()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    {/* The last resort: anything the page-level boundary in App doesn't catch (the shell itself, sign-in). */}
    <ErrorBoundary
      fallback={(error) => (
        <ErrorState
          variant="screen"
          title="Pica ran into a problem"
          errors={`Something broke while showing this page: ${error instanceof Error ? error.message : String(error)}`}
          onRetry={() => window.location.reload()}
        />
      )}
    >
      <AuthGate>
        <App />
      </AuthGate>
    </ErrorBoundary>
  </StrictMode>,
)
