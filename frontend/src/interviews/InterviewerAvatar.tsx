/**
 * The interviewer: a faceless bust in a blazer, standing in for people we know nothing about. It
 * stands on the bottom edge of the header it heads, which crops it at the chest. Pica's only
 * character is the magpie, so it has no face, no mood and no speech bubble (design/DESIGN.md,
 * Interview Prep Board).
 */
export default function InterviewerAvatar() {
  return (
    <svg className="prep-interviewer" width="68" height="64" viewBox="0 0 64 60" aria-hidden="true">
      <path d="M4 60c0-10 4.5-14.2 12.5-16.4L26 40.5h12l9.5 3.1C55.5 45.8 60 50 60 60Z" className="jacket" />
      <path d="M23.5 40 32 60l8.5-20Z" className="shirt" />
      <path d="M27 30h10v10.5L32 47l-5-6.5Z" className="skin" />
      <path d="M27 33.5h10v3.3c-2.8 2.9-7.2 2.9-10 0Z" className="skin-shade" />
      <path d="M27 37.8 32 46.5l-4.2 5.5-4.3-11.3ZM37 37.8 32 46.5l4.2 5.5 4.3-11.3Z" className="collar" />
      <path d="M23.7 40.3 32 60h-6l-7.7-9.3 3-1.9-3.3-2.7ZM40.3 40.3 32 60h6l7.7-9.3-3-1.9 3.3-2.7Z" className="lapel" />
      <path d="M22.5 20.8c-2.6-.8-3.9.9-3.4 3.3.4 2.1 1.8 3.5 3.9 3.2ZM41.5 20.8c2.6-.8 3.9.9 3.4 3.3-.4 2.1-1.8 3.5-3.9 3.2Z" className="skin-shade" />
      <path d="M21.8 22c0-7 4-11.5 10.2-11.5S42.2 15 42.2 22v2.5c0 6.7-5 11.7-10.2 11.7s-10.2-5-10.2-11.7Z" className="skin" />
      <path d="M21.8 23c-2.6-3.2-3.4-8.2-1.6-12C22.3 6.3 27 4 32.5 4c4 0 6.7 1.1 8.3 3.2 4.3 1.3 5 9.3 1.4 15.8-.2-3.3-1-5.7-2.7-7.7-4.7 1-9.5.3-13.2-2-2.5 2.2-4.2 5.5-4.5 9.7Z" className="hair" />
      <path d="M26.3 13.3c3.7 2.3 8.5 3 13.2 2 .3-1 .3-2 .1-3-4.3 1.2-9 1.1-12.3-.2-.4.3-.7.7-1 1.2Z" className="hair-light" />
    </svg>
  )
}
