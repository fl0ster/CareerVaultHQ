import { Monitor, Moon, Sun } from 'lucide-react'
import type { Theme } from './useTheme.ts'
import './themeSwitch.css'

const THEME_OPTIONS = [
  { id: 'light', label: 'Light', icon: Sun },
  { id: 'system', label: 'Match system', icon: Monitor },
  { id: 'dark', label: 'Dark', icon: Moon },
] as const

/** Light / system / dark, as a three-icon pill (the sidebar's foot, the setup wizard). */
export default function ThemeSwitch({ theme, onChange }: { theme: Theme; onChange: (theme: Theme) => void }) {
  return (
    <div className="theme-switch" role="radiogroup" aria-label="Colour theme">
      {THEME_OPTIONS.map((o) => {
        const Icon = o.icon
        return (
          <button
            key={o.id}
            type="button"
            role="radio"
            aria-checked={theme === o.id}
            className={theme === o.id ? 'active' : undefined}
            title={o.label}
            aria-label={o.label}
            onClick={() => onChange(o.id)}
          >
            <Icon size={15} strokeWidth={1.9} />
          </button>
        )
      })}
    </div>
  )
}
