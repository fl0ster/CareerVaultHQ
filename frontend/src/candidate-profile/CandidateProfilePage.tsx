import './candidate-profile.css'
import CandidateDetailsForm, { type DetailsSection } from './CandidateDetailsForm.tsx'

export default function CandidateProfilePage({ section }: { section: DetailsSection }) {
  return <CandidateDetailsForm section={section} />
}
