import { useState } from 'react'
import { Undo2 } from 'lucide-react'
import { describeError } from '../cv/api.ts'
import PlacePicker from '../places/PlacePicker.tsx'
import { type Application, type JobLocation, applicationsApi } from './api.ts'

type Props = {
  application: Application
  onChange: (application: Application) => void
}

const NOWHERE: JobLocation = { city: '', country: '' }
const same = (a: JobLocation, b: JobLocation) => a.city === b.city && a.country === b.country

/** Where the job is, as its description says, which can be overridden for this application (and
 * reset back to the parsed value). */
export default function Location({ application, onChange }: Props) {
  const { parsed_location: parsed, location_override: override } = application
  const { city, country } = override ?? parsed ?? NOWHERE
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const save = async (location_override: JobLocation | null) => {
    setBusy(true)
    setError(null)
    try {
      onChange(await applicationsApi.setOverrides(application.id, { location_override }))
    } catch (e) {
      setError(describeError(e))
    } finally {
      setBusy(false)
    }
  }
  const original = parsed ? [parsed.city, parsed.country].filter(Boolean).join(', ') : ''

  return (
    <section className="app-section app-pay" aria-labelledby={`app-location-${application.id}`}>
      <h3 id={`app-location-${application.id}`}>
        Location
        {override && (
          <button
            type="button"
            className="app-icon-btn"
            onClick={() => void save(null)}
            disabled={busy}
            title={`Back to the parsed location${original ? `: ${original}` : ' (none)'}`}
            aria-label="Back to the parsed location"
          >
            <Undo2 size={14} aria-hidden="true" />
          </button>
        )}
      </h3>
      <div className="app-location">
        <PlacePicker
          city={city}
          country={country}
          label="Location"
          disabled={busy}
          // Picking the parsed place again drops the override instead of copying it.
          onChange={(place) => void save(same(place, parsed ?? NOWHERE) ? null : place)}
        />
      </div>
      {error && <p className="error">{error}</p>}
    </section>
  )
}
