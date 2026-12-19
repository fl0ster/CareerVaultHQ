import { type KeyboardEvent, useEffect, useId, useRef, useState } from 'react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Plus, Search } from 'lucide-react'
import { describeError } from '../cv/api.ts'
import Picker from '../shell/Picker.tsx'
import { qk } from '../shell/queryClient.ts'
import { type CompanySuggestion, suggestCompanies } from './api.ts'
import { CompanyPill } from './CompanyTag.tsx'
import './companyPicker.css'

/** What is picked: text as it was typed, or a company of the list (by the text it was found with). */
type Choice = { typed: string; company: { id: string | null; name: string } | null }

type Props = {
  /** The company's name. */
  value: string
  companyId: string | null
  /** Called once, when the panel closes on a changed name. */
  onChange: (name: string) => void
  label: string
  disabled?: boolean
}

/** A company's name as underlined text, which opens a field to type another one in, over the known
 * companies it may be. Done, Enter or a click outside applies it; Cancel and Escape don't. */
export default function CompanyPicker({ value, companyId, onChange, label, disabled }: Props) {
  const panel = useRef<HTMLDivElement>(null)
  const current: Choice = { typed: '', company: { id: companyId, name: value } }
  const [choice, setChoice] = useState(current)
  const name = (choice.company?.name ?? choice.typed).trim()
  return (
    <Picker
      panel={panel}
      icon={null}
      text={value}
      label={label}
      panelClass="company-panel"
      disabled={disabled}
      onOpen={() => setChoice(current)}
      onApply={() => {
        if (name && name !== value) onChange(name)
      }}
      ready={!!name}
    >
      <Companies
        choice={choice}
        onChange={setChoice}
        label={label}
        onDone={() => {
          if (name) panel.current?.hidePopover()
        }}
      />
    </Picker>
  )
}

function Companies({
  choice,
  onChange,
  label,
  onDone,
}: {
  choice: Choice
  onChange: (choice: Choice) => void
  label: string
  /** Enter was pressed. */
  onDone: () => void
}) {
  const id = useId()
  const list = useRef<HTMLUListElement>(null)
  const { company } = choice
  const typed = choice.typed.trim()
  const { data, error, isPlaceholderData } = useQuery({
    queryKey: qk.companies.suggestions(typed),
    queryFn: ({ signal }) => suggestCompanies(typed, signal),
    // The list stays while the next one loads.
    placeholderData: keepPreviousData,
  })
  const exact = data?.find((c) => c.exact)
  // Only once the answer to what is typed is in: the list before it can't tell.
  const isNew = !!typed && !!data && !isPlaceholderData && !exact
  // The typed name itself (null) comes first when it is none of the known companies.
  const options: (CompanySuggestion | null)[] = [...(isNew ? [null] : []), ...(data ?? [])]
  const at = options.findIndex((o) => (company ? o?.id === company.id : o === (exact ?? null)))
  const optionId = (index: number) => `${id}-${index}`

  useEffect(() => {
    list.current?.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: 'nearest' })
  }, [at])

  const pick = (option: CompanySuggestion | null) => onChange({ ...choice, company: option })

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

  return (
    <>
      <label className="company-search">
        <Search size={16} aria-hidden="true" />
        <input
          type="text"
          role="combobox"
          aria-label={label}
          aria-expanded={options.length > 0}
          aria-controls={id}
          aria-autocomplete="list"
          aria-activedescendant={at >= 0 ? optionId(at) : undefined}
          autoComplete="off"
          spellCheck={false}
          autoFocus
          maxLength={256}
          placeholder="Type a name"
          value={company?.name ?? choice.typed}
          onFocus={(e) => e.currentTarget.select()}
          onChange={(e) => onChange({ typed: e.target.value, company: null })}
          onKeyDown={onKeyDown}
        />
      </label>
      <ul ref={list} id={id} className="company-options" role="listbox" aria-label="Known companies">
        {options.map((option, i) => (
          <li
            key={option?.id ?? ''}
            id={optionId(i)}
            role="option"
            aria-selected={i === at}
            // The field keeps the focus, for the arrows and Enter.
            onMouseDown={(e) => e.preventDefault()}
            onClick={() => pick(option)}
          >
            <span className="company-option-name">{option?.name ?? typed}</span>
            {option ? (
              <CompanyPill companyId={option.id} tag={option.tag} />
            ) : (
              <span className="company-option-new">
                <Plus size={13} aria-hidden="true" /> New company
              </span>
            )}
          </li>
        ))}
      </ul>
      {error && (
        <p className="error" role="alert">
          Could not load the companies: {describeError(error)}
        </p>
      )}
    </>
  )
}
