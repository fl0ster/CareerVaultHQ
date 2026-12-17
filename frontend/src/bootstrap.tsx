import { StrictMode } from 'react'
import { QueryClientProvider } from '@tanstack/react-query'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import AuthGate from './auth/AuthGate.tsx'
import { reloadWhenSignedOut } from './auth/api.ts'
import ErrorState from './mascot/ErrorState.tsx'
import ErrorBoundary from './shell/ErrorBoundary.tsx'
import { queryClient } from './shell/queryClient.ts'
import './shell/invalidation.ts'

/** Mount the app on `#root` (after any `configureExtensions`, see extensions.ts). */
export function renderApp(): void {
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
        <QueryClientProvider client={queryClient}>
          <AuthGate>
            <App />
          </AuthGate>
        </QueryClientProvider>
      </ErrorBoundary>
    </StrictMode>,
  )
}
