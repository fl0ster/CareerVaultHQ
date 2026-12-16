// The feature clips: the real app on a made-up career, recorded and encoded by
// scripts/landing-demo (see its README to record them again). Recorded in the app's dark
// theme; a clip with a `light` recording shows that one on the light theme.
import importWebm from './import.webm'
import importMp4 from './import.mp4'
import importPoster from './import-poster.webp'
import importLightWebm from './import-light.webm'
import importLightMp4 from './import-light.mp4'
import importLightPoster from './import-light-poster.webp'
import jobsWebm from './jobs.webm'
import jobsMp4 from './jobs.mp4'
import jobsPoster from './jobs-poster.webp'
import jobsLightWebm from './jobs-light.webm'
import jobsLightMp4 from './jobs-light.mp4'
import jobsLightPoster from './jobs-light-poster.webp'
import cvWebm from './cv.webm'
import cvMp4 from './cv.mp4'
import cvPoster from './cv-poster.webp'
import cvLightWebm from './cv-light.webm'
import cvLightMp4 from './cv-light.mp4'
import cvLightPoster from './cv-light-poster.webp'
import trackingWebm from './tracking.webm'
import trackingMp4 from './tracking.mp4'
import trackingPoster from './tracking-poster.webp'
import trackingLightWebm from './tracking-light.webm'
import trackingLightMp4 from './tracking-light.mp4'
import trackingLightPoster from './tracking-light-poster.webp'
import journalWebm from './journal.webm'
import journalMp4 from './journal.mp4'
import journalPoster from './journal-poster.webp'
import journalLightWebm from './journal-light.webm'
import journalLightMp4 from './journal-light.mp4'
import journalLightPoster from './journal-light-poster.webp'

export type Recording = { webm: string; mp4: string; poster: string }
export type ClipFiles = Recording & { light?: Recording }

export const CLIPS = {
  import: {
    webm: importWebm,
    mp4: importMp4,
    poster: importPoster,
    light: { webm: importLightWebm, mp4: importLightMp4, poster: importLightPoster },
  },
  jobs: {
    webm: jobsWebm,
    mp4: jobsMp4,
    poster: jobsPoster,
    light: { webm: jobsLightWebm, mp4: jobsLightMp4, poster: jobsLightPoster },
  },
  cv: {
    webm: cvWebm,
    mp4: cvMp4,
    poster: cvPoster,
    light: { webm: cvLightWebm, mp4: cvLightMp4, poster: cvLightPoster },
  },
  tracking: {
    webm: trackingWebm,
    mp4: trackingMp4,
    poster: trackingPoster,
    light: { webm: trackingLightWebm, mp4: trackingLightMp4, poster: trackingLightPoster },
  },
  journal: {
    webm: journalWebm,
    mp4: journalMp4,
    poster: journalPoster,
    light: { webm: journalLightWebm, mp4: journalLightMp4, poster: journalLightPoster },
  },
} satisfies Record<string, ClipFiles>
