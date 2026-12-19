import { type KeyboardEvent, useEffect, useId, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Globe, MapPin } from 'lucide-react'
import { describeError } from '../cv/api.ts'
import Picker from '../shell/Picker.tsx'
import { qk } from '../shell/queryClient.ts'
import { type City, findCities, findCountries, fold, loadCities } from './cities.ts'
import { findCountry, flagOf } from './countries.ts'
import './placePicker.css'

type Place = { city: string; country: string }

/** What is picked, with the country the city was picked in: in another one the city is dropped. */
type Choice = Place & {
  cityIn: string
  /** What is typed is no country's name. */
  unknown?: boolean
}

/** The city, unless another country has been picked since. */
const cityOf = ({ city, cityIn, country }: Choice) => (cityIn && country && country !== cityIn ? '' : city.trim())

const flag = (country: string) => {
  const known = findCountry(country)
  return known && <span aria-hidden="true">{flagOf(known.code)}</span>
}

type Props = Place & {
  /** Called once, when the panel closes on a changed place; either may be blank. */
  onChange: (place: Place) => void
  label: string
  disabled?: boolean
}

/** A city and its country as underlined text, which opens a field for each over a list to pick from.
 * A city brings its country along; one that is not on the list can be typed. Done, Enter or a click
 * outside applies it; Cancel and Escape don't. */
export default function PlacePicker({ city, country, onChange, label, disabled }: Props) {
  const panel = useRef<HTMLDivElement>(null)
  const current: Choice = { city, country, cityIn: country }
  const [choice, setChoice] = useState(current)
  return (
    <Picker
      panel={panel}
      icon={flag(country) ?? <MapPin size={14} aria-hidden="true" />}
      text={[city, country].filter(Boolean).join(', ') || 'Add a location'}
      label={label}
      panelClass="place-panel"
      disabled={disabled}
      onOpen={() => setChoice(current)}
      onApply={() => {
        const next = { city: cityOf(choice), country: choice.country }
        if (!choice.unknown && (next.city !== city || next.country !== country)) onChange(next)
      }}
      ready={!choice.unknown}
      clearLabel="Clear"
      onClear={city || country ? () => onChange({ city: '', country: '' }) : undefined}
    >
      <Places
        choice={choice}
        onChange={setChoice}
        onDone={() => {
          if (!choice.unknown) panel.current?.hidePopover()
        }}
      />
    </Picker>
  )
}

type Option = { key: string; name: string; country: string; selected: boolean; typed?: boolean; pick: Choice }

function Places({
  choice,
  onChange,
  onDone,
}: {
  choice: Choice
  onChange: (choice: Choice) => void
  /** Enter was pressed. */
  onDone: () => void
}) {
  const id = useId()
  const list = useRef<HTMLUListElement>(null)
  const [field, setField] = useState<'city' | 'country'>('city')
  // What the list is filtered by. It stays in its field until something is picked from the list.
  const [query, setQuery] = useState('')
  const [typing, setTyping] = useState(false)
  // The country from before typing a city: its cities come first.
  const [home, setHome] = useState(choice.country)
  const { data: cities, error } = useQuery({ queryKey: qk.cities, queryFn: loadCities, staleTime: Infinity })
  const city = cityOf(choice)
  const { country } = choice

  const inCity = (c: City): Choice => ({ city: c.name, country: c.country.name, cityIn: c.country.name })
  const asTyped = (text: string): Choice => ({ city: text.trim(), country: home, cityIn: home })

  const cityOptions = (): Option[] => {
    const found = findCities(cities ?? [], query, home)
    const options = found.map((c) => ({
      key: `${c.country.code} ${c.name}`,
      name: c.name,
      country: c.country.name,
      selected: c.name === city && c.country.name === country,
      pick: inCity(c),
    }))
    const typed = query.trim()
    // It may be too small to be listed, also where a larger one elsewhere has its name.
    if (!typed || !cities || found.some((c) => c.folded === fold(typed) && (!home || c.country.name === home))) {
      return options
    }
    return [
      { key: '', name: typed, country: home, selected: typed === city && country === home, typed: true, pick: asTyped(typed) },
      ...options,
    ]
  }
  const options: Option[] =
    field === 'city'
      ? cityOptions()
      : findCountries(query).map((c) => ({
          key: c.code,
          name: c.name,
          country: c.name,
          selected: c.name === country,
          pick: { ...choice, country: c.name, unknown: false },
        }))
  const at = options.findIndex((o) => o.selected)
  const optionId = (index: number) => `${id}-${index}`

  useEffect(() => {
    const selected = list.current?.querySelector('[aria-selected="true"]')
    if (selected) selected.scrollIntoView({ block: 'nearest' })
    else list.current?.scrollTo({ top: 0 })
  }, [at, field, query])

  const enter = (next: 'city' | 'country') => {
    setField(next)
    setQuery('')
    setTyping(false)
    setHome(country)
    // What no country was found for is gone from its field.
    if (choice.unknown) onChange({ ...choice, unknown: false })
  }

  const type = (text: string) => {
    setQuery(text)
    setTyping(true)
    // The best match is picked at once, so that Done applies it.
    if (field === 'country') {
      const best = text.trim() ? findCountries(text)[0] : undefined
      onChange({ ...choice, country: best?.name ?? '', unknown: !!text.trim() && !best })
    } else {
      const best = text.trim() ? findCities(cities ?? [], text, home, 1)[0] : undefined
      // Not one whose name only has it further on.
      onChange(best?.folded.startsWith(fold(text)) ? inCity(best) : asTyped(text))
    }
  }

  const pick = (option: Option) => {
    setTyping(false)
    onChange(option.pick)
  }

  const onKeyDown = (e: KeyboardEvent) => {
    if (e.nativeEvent.isComposing) return
    if (e.key === 'Enter') {
      // Closing moves the focus to the text, which this key would otherwise press.
      e.preventDefault()
      onDone()
    } else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault()
      const to = e.key === 'ArrowDown' ? at + 1 : at - 1
      if (to >= 0 && to < options.length) pick(options[to])
    }
  }

  const input = (name: 'city' | 'country', label: string) => ({
    type: 'text',
    role: 'combobox',
    'aria-label': label,
    'aria-expanded': field === name && options.length > 0,
    'aria-controls': id,
    'aria-autocomplete': 'list' as const,
    'aria-activedescendant': field === name && at >= 0 ? optionId(at) : undefined,
    autoComplete: 'off',
    spellCheck: false,
    placeholder: label,
    value: typing && field === name ? query : name === 'city' ? city : country,
    onFocus: (e: { currentTarget: HTMLInputElement }) => {
      enter(name)
      e.currentTarget.select()
    },
    onChange: (e: { target: { value: string } }) => type(e.target.value),
    onKeyDown,
  })

  const hint = error
    ? null
    : field === 'country'
      ? 'No country has this name.'
      : !cities
        ? 'Loading the cities…'
        : 'Type a city. Its country is filled in for you.'

  return (
    <>
      <div className="place-fields">
        <label className="picker-search">
          <MapPin size={16} aria-hidden="true" />
          <input {...input('city', 'City')} autoFocus maxLength={256} />
        </label>
        <label className="picker-search">
          {flag(country) ?? <Globe size={16} aria-hidden="true" />}
          <input {...input('country', 'Country')} />
        </label>
      </div>
      <div className="place-list">
        <ul
          ref={list}
          id={id}
          className="picker-options"
          role="listbox"
          aria-label={field === 'city' ? 'Cities' : 'Countries'}
        >
          {options.map((option, i) => (
            <li
              key={option.key}
              id={optionId(i)}
              role="option"
              aria-selected={option.selected}
              // The field keeps the focus, for the arrows and Enter.
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => pick(option)}
            >
              <span className="picker-option-name">
                {field === 'country' && flag(option.name)} {option.name}
              </span>
              {field === 'city' && (
                <small>
                  {option.typed && 'As typed'}
                  {option.typed && option.country && ' · '}
                  {option.country} {flag(option.country)}
                </small>
              )}
            </li>
          ))}
        </ul>
        {options.length === 0 && hint && <p className="picker-hint">{hint}</p>}
      </div>
      {error && (
        <p className="error" role="alert">
          Could not load the cities: {describeError(error)}
        </p>
      )}
    </>
  )
}
