import { pageHref } from '../shell/nav.ts'

/** Where a round's Prepare view lives: `#/interviews/<application>/<round>`. */
export const prepHref = (applicationId: number, eventId: number) => `${pageHref('interviews', applicationId)}/${eventId}`

/** The page a Prepare view was opened from (kept for the tab, so it survives a reload). */
const KEY = 'pica-prep-return'

/** Remembers the current page (the Interviews list, or an application's detail) as where the
 * Prepare view at `prep` leads back to. */
export function rememberPrepReturn(prep: string) {
  try {
    sessionStorage.setItem(KEY, JSON.stringify({ prep, from: window.location.hash || pageHref('interviews') }))
  } catch {
    /* storage unavailable: Back goes to the Interviews list */
  }
}

/** Where the Prepare view at `prep` leads back to: the page it was opened from, else the
 * Interviews list (a link from elsewhere, e.g. a bookmark). */
export function prepReturn(prep: string): { href: string; toApplication: boolean } {
  let from: string | null = null
  try {
    const saved = JSON.parse(sessionStorage.getItem(KEY) ?? 'null')
    if (saved?.prep === prep && typeof saved.from === 'string') from = saved.from
  } catch {
    /* nothing remembered */
  }
  const list = pageHref('interviews')
  // `#/<page>/<id>`: an application's detail (on Applications, Interviews or Offers).
  const toApplication = from != null && /^#\/[a-z-]+\/\d+$/.test(from)
  return { href: toApplication ? from! : list, toApplication }
}
