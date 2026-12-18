/**
 * The interviewer: a faceless bust in a blazer, standing in for people we know nothing about. It
 * stands on the bottom edge of the header it heads, which crops it at the chest. Pressing it turns
 * quiz mode on and off: in it, they wear glasses and hold up a question card, which peeks out from
 * behind their shoulder on hover. Pica's only character is the magpie, so it has no face, no mood
 * and no speech bubble (design/DESIGN.md, Interview Prep Board).
 */
export default function InterviewerAvatar({ quiz, onToggle }: { quiz: boolean; onToggle: () => void }) {
  return (
    <button
      type="button"
      className="prep-interviewer"
      aria-label="Quiz mode"
      aria-pressed={quiz}
      title={quiz ? 'Leave quiz mode: show every answer' : 'Quiz me: hide the answers, open one at a time'}
      onClick={onToggle}
    >
      <svg width="76" height="64" viewBox="0 0 71.25 60" aria-hidden="true">
        <g className="quiz-card">
          <g transform="rotate(9 57 30)">
            <rect x="46.5" y="12" width="20" height="34" rx="3.5" className="paper" />
            <path d="M52.9 21.4c.2-2.2 1.8-3.6 4-3.6 2.3 0 4 1.4 4 3.5 0 2.9-3.9 3-3.9 5.7" className="mark" />
            <circle cx="57" cy="31.4" r="1.5" className="mark-dot" />
          </g>
        </g>
        <path d="M4 60c0-10 4.5-14.2 12.5-16.4L26 40.5h12l9.5 3.1C55.5 45.8 60 50 60 60Z" className="jacket" />
        <path d="M23.5 40 32 60l8.5-20Z" className="shirt" />
        <path d="M27 30h10v10.5L32 47l-5-6.5Z" className="skin" />
        <path d="M27 33.5h10v3.3c-2.8 2.9-7.2 2.9-10 0Z" className="skin-shade" />
        <path d="M24 40.2 32 60H26L18 44ZM40 40.2 32 60H38L46 44Z" className="lapel" />
        <path d="M22.5 20.8c-2.6-.8-3.9.9-3.4 3.3.4 2.1 1.8 3.5 3.9 3.2ZM41.5 20.8c2.6-.8 3.9.9 3.4 3.3-.4 2.1-1.8 3.5-3.9 3.2Z" className="skin-shade" />
        <path d="M21.8 22c0-7 4-11.5 10.2-11.5S42.2 15 42.2 22v2.5c0 6.7-5 11.7-10.2 11.7s-10.2-5-10.2-11.7Z" className="skin" />
        <path d="M21.8 23c-2.6-3.2-3.4-8.2-1.6-12C22.3 6.3 27 4 32.5 4 39.5 4 44.3 7.8 44.6 13.5 44.8 17 43.8 20.3 42.2 23c-.2-3.3-1-5.7-2.7-7.7-4.7 1-9.5.3-13.2-2-2.5 2.2-4.2 5.5-4.5 9.7Z" className="hair" />
        <g className="glasses">
          <path d="M20.5 22.6h2M41.5 22.6h2M31 22.6q1-1.2 2 0" className="frame" />
          <circle cx="26.7" cy="23.4" r="4.5" className="frame lens" />
          <circle cx="37.3" cy="23.4" r="4.5" className="frame lens" />
          <path d="m25.2 24.7 2.6-3M35.8 24.7l2.6-3" className="glint" />
        </g>
      </svg>
    </button>
  )
}
