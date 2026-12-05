import { LogOut } from 'lucide-react'
import './candidate-profile.css'
import CandidateDetailsForm from './CandidateDetailsForm.tsx'
import { authApi } from '../auth/api.ts'

export default function CandidateProfilePage() {
  return (
    <>
      <CandidateDetailsForm />
      <div className="cp-actions cp-signout">
        <button type="button" className="secondary" onClick={() => authApi.logout().finally(() => window.location.reload())}>
          <LogOut size={16} strokeWidth={1.8} aria-hidden="true" /> Sign out
        </button>
      </div>
    </>
  )
}
