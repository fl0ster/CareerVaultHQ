import { type KeyboardEvent, useEffect, useId, useRef, useState } from 'react'
import { Globe, MapPin } from 'lucide-react'
import Picker from '../shell/Picker.tsx'
import { findCountries, findCountry, flagOf } from './countries.ts'
import './placePicker.css'

type Place = { city: string; country: string }

/** What is picked, with the country the city was typed in: in another one the city is dropped. */
type Choice = Place & {
  cityIn: string
  /** What is typed is no country's name. */
  unknown?: boolean
}

/** The city, unless another country has been picked since. */
const cityOf = ({ city, cityIn, country }: Choice) => (cityIn && country && country !== cityIn ? '' : city)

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

/** A city and its country as underlined text, which opens the list of countries with a field to
 * filter it, and one for any city. Done, Enter in the city or a click outside applies it; Cancel and
 * Escape don't. */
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
        const next = { city: cityOf(choice).trim(), country: choice.country }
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

function Places({
  choice,
  onChange,
  onDone,
}: {
  choice: Choice
  onChange: (choice: Choice) => void
  /** Enter was pressed in the city. */
  onDone: () => void
}) {
  const id = useId()
  const list = useRef<HTMLUListElement>(null)
  const cityField = useRef<HTMLInputElement>(null)
  // What is typed as the country, which filters the list, until a country is picked from it.
  const [query, setQuery] = useState('')
  const [typing, setTyping] = useState(false)
  const { country } = choice
  const options = findCountries(query)
  const at = options.findIndex((c) => c.name === country)
  const optionId = (index: number) => `${id}-${index}`

  useEffect(() => {
    const selected = list.current?.querySelector('[aria-selected="true"]')
    if (selected) selected.scrollIntoView({ block: 'nearest' })
    else list.current?.scrollTo({ top: 0 })
  }, [at, query])

  const type = (text: string) => {
    setQuery(text)
    setTyping(true)
    // The best match is picked at once, so that Done applies it.
    const best = text.trim() ? findCountries(text)[0] : undefined
    onChange({ ...choice, country: best?.name ?? '', unknown: !!text.trim() && !best })
  }

  const pick = (name: string) => {
    setTyping(false)
    onChange({ ...choice, country: name, unknown: false })
  }

  const onCountryKey = (e: KeyboardEvent) => {
    if (e.nativeEvent.isComposing) return
    if (e.key === 'Enter') {
      e.preventDefault()
      if (!choice.unknown) cityField.current?.focus()
    } else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault()
      const to = e.key === 'ArrowDown' ? at + 1 : at - 1
      if (to >= 0 && to < options.length) pick(options[to].name)
    }
  }

  return (
    <>
      <div className="place-fields">
        <label className="picker-search">
          {flag(country) ?? <Globe size={16} aria-hidden="true" />}
          <input
            type="text"
            role="combobox"
            aria-label="Country"
            aria-expanded={options.length > 0}
            aria-controls={id}
            aria-autocomplete="list"
            aria-activedescendant={at >= 0 ? optionId(at) : undefined}
            autoComplete="off"
            spellCheck={false}
            autoFocus
            placeholder="Country"
            value={typing ? query : country}
            onFocus={(e) => e.currentTarget.select()}
            onChange={(e) => type(e.target.value)}
            onKeyDown={onCountryKey}
          />
        </label>
        <label className="picker-search">
          <MapPin size={16} aria-hidden="true" />
          <input
            ref={cityField}
            type="text"
            aria-label="City"
            autoComplete="off"
            spellCheck={false}
            maxLength={256}
            placeholder="City"
            value={cityOf(choice)}
            onFocus={(e) => {
              e.currentTarget.select()
              setQuery('')
              setTyping(false)
              // What no country was found for is gone from its field.
              if (choice.unknown) onChange({ ...choice, unknown: false })
            }}
            onChange={(e) => onChange({ ...choice, city: e.target.value, cityIn: country })}
            onKeyDown={(e) => {
              if (e.key !== 'Enter' || e.nativeEvent.isComposing) return
              // Closing moves the focus to the text, which this key would otherwise press.
              e.preventDefault()
              onDone()
            }}
          />
        </label>
      </div>
      <div className="place-list">
        <ul ref={list} id={id} className="picker-options" role="listbox" aria-label="Countries">
          {options.map((c, i) => (
            <li
              key={c.code}
              id={optionId(i)}
              role="option"
              aria-selected={i === at}
              // The field keeps the focus, for the arrows and Enter.
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => pick(c.name)}
            >
              <span className="picker-option-name">
                {flag(c.name)} {c.name}
              </span>
            </li>
          ))}
        </ul>
        {options.length === 0 && <p className="picker-hint">No country has this name.</p>}
      </div>
    </>
  )
}
