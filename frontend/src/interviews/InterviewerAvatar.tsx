/**
 * The interviewer: a faceless bust on a neutral disc, standing in for people we know nothing
 * about. Plain on purpose: Pica's only character is the magpie, so it has no face, no mood and no
 * speech bubble (design/DESIGN.md, Interview Prep Board).
 */
export default function InterviewerAvatar({ size = 44 }: { size?: number }) {
  return (
    <svg className="prep-interviewer" width={size} height={size} viewBox="0 0 44 44" aria-hidden="true">
      <circle cx="22" cy="22" r="22" className="ground" />
      {/* Shoulders, cropped by the disc. */}
      <path d="M5.4 36.3C7.6 30.6 14 28.6 22 28.6s14.4 2 16.6 7.7A22 22 0 0 1 22 44 22 22 0 0 1 5.4 36.3Z" className="jacket" />
      <path d="M17 28.8 22 37 27 28.8Z" className="shirt" />
      <path d="M20.8 33h2.4l1 7L22 42.5l-2.2-2.5Z" className="tie" />
      <rect x="19.2" y="22" width="5.6" height="8.6" rx="2.8" className="neck" />
      <ellipse cx="22" cy="16.4" rx="7.8" ry="8.9" className="head" />
    </svg>
  )
}
