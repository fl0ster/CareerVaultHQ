import { COUNTRIES, type Country } from './countries.ts'

export type City = { name: string; country: Country; folded: string }

/** Without case and accents, so "krakow" finds "Kraków". */
export const fold = (text: string) =>
  text
    .normalize('NFD')
    .replace(/\p{M}/gu, '')
    .toLowerCase()
    .replace(/[łøđı’]/g, (c) => ({ ł: 'l', ø: 'o', đ: 'd', ı: 'i' })[c] ?? "'")
    .trim()

/** The cities of over 15,000 people, the largest first (scripts/update-cities.py). Loaded only once
 * they are asked for. */
export async function loadCities(): Promise<City[]> {
  const { default: text } = await import('./cities.txt?raw')
  const countries = new Map(COUNTRIES.map((c) => [c.code, c]))
  return text.split('\n').flatMap((line) => {
    const [code, name] = line.split('\t')
    const country = countries.get(code)
    return country ? [{ name, country, folded: fold(name) }] : []
  })
}

/** How well a name matches what is typed: the whole of it, its start, or the start of a later word
 * (0 to 2); -1 for none. Both are folded. */
function rank(name: string, typed: string): number {
  if (name === typed) return 0
  if (name.startsWith(typed)) return 1
  return name.includes(` ${typed}`) || name.includes(`-${typed}`) ? 2 : -1
}

/** The best matches, of equal ones those in `home` (a country's name) first; with nothing typed, its
 * largest cities. */
export function findCities(cities: City[], typed: string, home: string, limit = 50): City[] {
  const query = fold(typed)
  if (!query) return home ? cities.filter((c) => c.country.name === home).slice(0, limit) : []
  const found: City[][] = [[], [], [], [], [], []]
  for (const city of cities) {
    const at = rank(city.folded, query)
    if (at >= 0) found[at * 2 + (city.country.name === home ? 0 : 1)].push(city)
  }
  return found.flat().slice(0, limit)
}

/** The countries whose name matches what is typed, the best first; all of them with nothing typed. */
export function findCountries(typed: string): Country[] {
  const query = fold(typed)
  if (!query) return COUNTRIES
  return COUNTRIES.map((country) => ({ country, at: rank(fold(country.name), query) }))
    .filter(({ at }) => at >= 0)
    .sort((a, b) => a.at - b.at)
    .map(({ country }) => country)
}
