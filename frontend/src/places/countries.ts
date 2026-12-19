/** Countries a candidate can live in (the job-matching location) or a career entry was in. Stored
 * (and sent to the scoring prompts) by English name; the ISO code only gives the flag. */

// UN member states plus a few commonly listed territories (HK, TW, PR, XK, ...).
const CODES = (
  'AD AE AF AG AL AM AO AR AT AU AZ BA BB BD BE BF BG BH BI BJ BN BO BR BS BT BW BY BZ CA CD ' +
  'CF CG CH CI CL CM CN CO CR CU CV CY CZ DE DJ DK DM DO DZ EC EE EG ER ES ET FI FJ FM FR GA ' +
  'GB GD GE GH GM GN GQ GR GT GW GY HK HN HR HT HU ID IE IL IN IQ IR IS IT JM JO JP KE KG KH ' +
  'KI KM KN KP KR KW KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MG MH MK ML MM MN MO MR ' +
  'MT MU MV MW MX MY MZ NA NE NG NI NL NO NP NR NZ OM PA PE PG PH PK PL PR PS PT PW PY QA RO ' +
  'RS RU RW SA SB SC SD SE SG SI SK SL SM SN SO SR SS ST SV SY SZ TD TG TH TJ TL TM TN TO TR ' +
  'TT TV TW TZ UA UG US UY UZ VA VC VE VN VU WS XK YE ZA ZM ZW'
).split(' ')

const regionNames = new Intl.DisplayNames(['en'], { type: 'region' })
// Browsers name these differently (or not at all); the backend knows them by these names.
const NAMES: Record<string, string> = { CN: 'China', HK: 'Hong Kong', MO: 'Macao', PS: 'Palestine', XK: 'Kosovo' }
const nameOf = (code: string) => NAMES[code] ?? regionNames.of(code) ?? code

export type Country = { code: string; name: string }

export const COUNTRIES: Country[] = CODES.map((code) => ({ code, name: nameOf(code) })).sort((a, b) =>
  a.name.localeCompare(b.name),
)

/** The flag emoji of a two-letter country code (regional indicator symbols). */
export const flagOf = (code: string) =>
  String.fromCodePoint(...[...code.toUpperCase()].map((c) => 0x1f1e6 + c.charCodeAt(0) - 65))

/** The listed country with this name, ignoring case; undefined for an unlisted (older free-text) value. */
export function findCountry(name: string): Country | undefined {
  const key = name.trim().toLowerCase()
  return key ? COUNTRIES.find((c) => c.name.toLowerCase() === key) : undefined
}

/** Without case and accents, so "turkiye" finds "Türkiye". */
const fold = (text: string) =>
  text
    .normalize('NFD')
    .replace(/\p{M}/gu, '')
    .replace(/’/g, "'")
    .toLowerCase()
    .trim()

/** The countries with a word that starts with what is typed, those whose name starts with it first;
 * all of them with nothing typed. */
export function findCountries(typed: string): Country[] {
  const query = fold(typed)
  if (!query) return COUNTRIES
  const starts = COUNTRIES.filter((c) => fold(c.name).startsWith(query))
  return [...starts, ...COUNTRIES.filter((c) => !starts.includes(c) && fold(c.name).includes(` ${query}`))]
}
