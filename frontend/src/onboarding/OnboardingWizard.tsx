import { useEffect, useState } from 'react'
import { WORK_MODES } from '../applications/api.ts'
import { type CandidateDetailsInput, DEFAULT_GROWTH_REACH } from '../candidate-profile/api.ts'
import { loadCandidateDetails } from '../candidate-profile/store.ts'
import ErrorState from '../mascot/ErrorState.tsx'
import type { WorkHistoryExport } from '../work-history/api.ts'
import { type CvImportResult, mergeDetails } from '../work-history/cvImport.ts'
import CvStep from './CvStep.tsx'
import DoneStep from './DoneStep.tsx'
import DetailsStep from './DetailsStep.tsx'
import HistoryStep from './HistoryStep.tsx'
import WizardFrame from './WizardFrame.tsx'

const EMPTY_DETAILS: CandidateDetailsInput = {
  first_name: '',
  last_name: '',
  email: '',
  phone: '',
  website: '',
  github: '',
  linkedin: '',
  location: '',
  country: '',
  growth_reach: DEFAULT_GROWTH_REACH,
  work_modes: WORK_MODES.map((m) => m.key),
  photo: '',
  languages: [],
}

/** The fields the details step shows that hold a value read from the CV. */
const CV_FIELDS = ['first_name', 'last_name', 'email', 'phone', 'location', 'linkedin'] as const

type Step = 'cv' | 'details' | 'career'

/**
 * The rest of the setup wizard once the account exists (step 1, on the sign-in screen): drop a
 * CV, check the personal details, check the work history. Each step saves as it goes, so a
 * reload starts again at the CV step with what was saved. Finishing marks the account as set
 * up (`POST /api/auth/onboarded`); a finish screen celebrates, and `onDone` opens the app.
 */
export default function OnboardingWizard({ onDone }: { onDone: () => void }) {
  const [step, setStep] = useState<Step>('cv')
  const [cv, setCv] = useState<CvImportResult | null>(null)
  /** The details draft: the saved row, with a CV's values in its blank fields. */
  const [details, setDetails] = useState<CandidateDetailsInput | null>(null)
  const [fromCv, setFromCv] = useState<ReadonlySet<string>>(new Set())
  const [history, setHistory] = useState<WorkHistoryExport[]>([])
  const [loadError, setLoadError] = useState<string | null>(null)
  // Bumped by Try again; the saved details are (re)loaded on every change.
  const [attempt, setAttempt] = useState(0)
  /** Everything is saved: the finish screen shows until the user opens the app. */
  const [finished, setFinished] = useState(false)

  useEffect(() => {
    // Saved earlier (a reload mid-wizard, or a profile from before the wizard).
    loadCandidateDetails().then(
      (saved) => {
        setLoadError(null)
        setDetails((d) => d ?? (saved ? { ...EMPTY_DETAILS, ...saved } : EMPTY_DETAILS))
      },
      (err) => setLoadError(err instanceof Error ? err.message : String(err)),
    )
  }, [attempt])

  const afterCv = (result: CvImportResult | null) => {
    if (result && result !== cv) {
      const base = details ?? EMPTY_DETAILS
      const merged = mergeDetails(base, result.candidate_details).details
      setDetails(merged)
      setFromCv(new Set(CV_FIELDS.filter((k) => base[k].trim() === '' && merged[k].trim() !== '')))
      setHistory(result.work_history)
      setCv(result)
    }
    setStep('details')
  }

  // The same frame as the steps, so the bar fills on from the last step to 100%.
  if (finished) {
    return (
      <WizardFrame step="career" complete>
        <DoneStep onOpen={onDone} />
      </WizardFrame>
    )
  }

  if (loadError) {
    return (
      <WizardFrame step={step}>
        <ErrorState errors={`Could not load your profile: ${loadError}`} onRetry={() => setAttempt((a) => a + 1)} />
      </WizardFrame>
    )
  }

  return (
    <WizardFrame step={step}>
      {step === 'cv' && <CvStep result={cv} onNext={afterCv} />}
      {step === 'details' &&
        (details ? (
          <DetailsStep
            initial={details}
            fromCv={fromCv}
            onBack={(draft) => {
              setDetails(draft)
              setStep('cv')
            }}
            onNext={(saved) => {
              setDetails(saved)
              setStep('career')
            }}
          />
        ) : (
          <p className="wizard-loading" role="status">
            <span className="spinner" aria-hidden="true" /> Loading your details…
          </p>
        ))}
      {step === 'career' && (
        <HistoryStep
          entries={history}
          onChange={setHistory}
          fromCv={cv !== null}
          onBack={() => setStep('details')}
          onDone={() => setFinished(true)}
        />
      )}
    </WizardFrame>
  )
}
