/**
 * The interviewer: an abstract, faceless bust standing in for people we know nothing about, cut like
 * the magpie from a few flat, round masses with pointed tips: the hair is a wing over the head, the
 * blazer's near side a wing over the shirt. It stands on the bottom edge of the header it heads. No
 * face, no mood and no speech bubble (design/DESIGN.md, Interview Prep Board).
 */
export default function InterviewerAvatar() {
  return (
    <svg className="prep-interviewer" width="68" height="64" viewBox="0 0 64 60" aria-hidden="true">
      <path d="M4 60C4 44 15 34.5 32 34.5S60 44 60 60Z" className="cloth" />
      <path d="M24 33H42C47 41 43.5 51.5 35.5 58 27 53 22 43 24 33Z" className="shirt" />
      <path d="M4 60C4 46.5 11.5 37.5 24 35.2 23.5 46.5 32 56 46 60Z" className="wing" />
      <circle cx="33" cy="22.5" r="14.5" className="skin" />
      <path d="M53 11.5C48.5 6 41.5 3 33.5 3 22 3 14.5 11 14.5 20.5 14.5 26 16.5 30.5 20 34 21 25.5 25.5 20 33 19.2 41.5 18.7 48.5 17 53 11.5Z" className="cloth" />
    </svg>
  )
}
