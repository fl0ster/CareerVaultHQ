/**
 * The setup wizard's steps, in order. Creating the account is the first one, so the progress
 * bar already has a segment filled when the wizard opens. Each step has its own middle layer in
 * ParallaxScene, in this order.
 */
export const STEPS = [
  { id: 'account', label: 'Account' },
  { id: 'cv', label: 'CV' },
  { id: 'details', label: 'Details' },
  { id: 'career', label: 'Career' },
] as const

export type StepId = (typeof STEPS)[number]['id']

export const stepIndex = (id: StepId) => STEPS.findIndex((s) => s.id === id)
