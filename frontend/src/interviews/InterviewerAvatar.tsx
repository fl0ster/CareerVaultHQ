/**
 * The interviewer: a faceless bust standing in for people we know nothing about. It stands on the
 * bottom edge of the header it heads, which crops it at the chest. Plain on purpose: Pica's only
 * character is the magpie, so it has no face, no mood and no speech bubble (design/DESIGN.md,
 * Interview Prep Board).
 */
export default function InterviewerAvatar() {
  return (
    <svg className="prep-interviewer" width="60" height="56" viewBox="0 0 60 56" aria-hidden="true">
      <path d="M3 56C3 43 14 38.5 30 38.5S57 43 57 56Z" className="jacket" />
      <path d="M23 38.8 30 51 37 38.8Z" className="shirt" />
      <path d="M28.5 45h3l1.3 11h-5.6Z" className="tie" />
      <rect x="26" y="27" width="8" height="15" rx="4" className="neck" />
      <ellipse cx="30" cy="19.5" rx="10.5" ry="12" className="head" />
    </svg>
  )
}
