import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { polyfillCountryFlagEmojis } from 'country-flag-emoji-polyfill'
import flagFontUrl from 'country-flag-emoji-polyfill/dist/TwemojiCountryFlags.woff2?url'
import './index.css'
import App from './App.tsx'
import AuthGate from './auth/AuthGate.tsx'
import { reloadWhenSignedOut } from './auth/api.ts'

reloadWhenSignedOut()
// Windows has no flag emoji: load a flag font there (self-hosted, not from a CDN).
polyfillCountryFlagEmojis('Twemoji Country Flags', flagFontUrl)

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <AuthGate>
      <App />
    </AuthGate>
  </StrictMode>,
)
