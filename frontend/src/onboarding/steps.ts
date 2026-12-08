import career from './art/career.webp'
import cv from './art/cv.webp'
import details from './art/details.webp'
import password from './art/password.webp'

/**
 * The setup wizard's steps, in order. Creating the account is the first one, so the progress
 * bar already has a segment filled when the wizard opens. Each step has its own magpie scene
 * (design/mascot/source/scenes, keyed by design/mascot/tools/cut_scenes.py).
 */
export const STEPS = [
  {
    id: 'account',
    label: 'Account',
    art: password,
    heading: 'First, a key to your vault.',
    blurb: 'Your account keeps your career, applications and CVs to yourself.',
  },
  {
    id: 'cv',
    label: 'CV',
    art: cv,
    heading: 'Bring your CV along.',
    blurb: 'The magpie reads it and fills in your details and work history, so you only check them.',
  },
  {
    id: 'details',
    label: 'Details',
    art: details,
    heading: 'Who are you?',
    blurb: 'Your name and contacts go at the top of every CV Pica tailors for you.',
  },
  {
    id: 'career',
    label: 'Career',
    art: career,
    heading: 'Your career, in one place.',
    blurb: 'Every position you add is something Pica can draw on when it writes a CV for a job.',
  },
] as const

export type StepId = (typeof STEPS)[number]['id']

export const stepIndex = (id: StepId) => STEPS.findIndex((s) => s.id === id)
