import { useEffect, useState } from 'react'
import UsageMeter from '../shell/UsageMeter.tsx'
import { type Allowance, getAllowance } from './api.ts'
import { formatUsd } from './format.ts'

/** The managed service's monthly AI allowance, above the Cost page's spend report. */
export default function AllowanceMeter() {
  const [allowance, setAllowance] = useState<Allowance | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    getAllowance(controller.signal).then(setAllowance, () => {
      /* the report below shows its own error */
    })
    return () => controller.abort()
  }, [])

  if (!allowance || allowance.limit === null) return null
  const renews = new Date(allowance.resets_at).toLocaleDateString(undefined, {
    day: 'numeric',
    month: 'long',
    timeZone: 'UTC',
  })
  return (
    <section className="cost-allowance" aria-label="AI allowance">
      <UsageMeter
        label="AI allowance this month"
        value={allowance.used}
        max={allowance.limit}
        text={`${formatUsd(allowance.used)} of ${formatUsd(allowance.limit)}`}
        full={allowance.blocked !== null}
      />
      <p>
        {allowance.blocked ??
          `Pica covers the AI it uses for you, up to this much a month. It renews on ${renews}. Once it is used up, new jobs wait to be scored until then.`}
      </p>
    </section>
  )
}
