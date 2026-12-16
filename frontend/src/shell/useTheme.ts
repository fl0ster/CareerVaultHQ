import { useCallback, useEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { useStoredState } from './useStoredState.ts'

export const THEMES = ['system', 'light', 'dark'] as const
export type Theme = (typeof THEMES)[number]

/** Whether a theme switch can be revealed with a view transition (index.css, `theme-revealing`). */
export function canRevealTheme() {
  return !!document.startViewTransition && !window.matchMedia('(prefers-reduced-motion: reduce)').matches
}

/** True while the OS asks for dark colours, following it as it changes. */
export function usePrefersDark() {
  const query = '(prefers-color-scheme: dark)'
  const [dark, setDark] = useState(() => window.matchMedia(query).matches)
  useEffect(() => {
    const media = window.matchMedia(query)
    const update = () => setDark(media.matches)
    media.addEventListener('change', update)
    return () => media.removeEventListener('change', update)
  }, [])
  return dark
}

/** Light, dark or follow the OS; applied as `data-theme` on <html>. */
export function useTheme() {
  const [theme, storeTheme] = useStoredState<Theme>('cv-theme', THEMES, 'system')
  const applied = useRef(theme)

  useEffect(() => {
    const root = document.documentElement
    // Cross-fade colours on a user-initiated switch, but not on mount (StrictMode runs this
    // twice there; a second run that faded would also cut short every other transition).
    let timer: number | undefined
    if (applied.current !== theme) {
      root.classList.add('theme-switching')
      timer = window.setTimeout(() => root.classList.remove('theme-switching'), 320)
    }
    applied.current = theme
    if (theme === 'system') root.removeAttribute('data-theme')
    else root.setAttribute('data-theme', theme)
    return () => {
      if (timer) window.clearTimeout(timer)
      root.classList.remove('theme-switching')
    }
  }, [theme])

  // The new theme is revealed over a still of the old one, through a soft circle growing from
  // the bottom centre; without view transitions (or with reduced motion) the colours cross-fade.
  const setTheme = useCallback(
    (next: Theme) => {
      if (!canRevealTheme()) return storeTheme(next)
      const root = document.documentElement
      root.classList.add('theme-revealing')
      const reveal = document.startViewTransition(() => flushSync(() => storeTheme(next)))
      void reveal.finished.finally(() => root.classList.remove('theme-revealing'))
    },
    [storeTheme],
  )

  return [theme, setTheme] as const
}
