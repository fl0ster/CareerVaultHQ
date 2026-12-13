/** 0: too short to accept (under 8, the server's minimum); 1 weak; 2 fair; 3 strong. */
export type Strength = 0 | 1 | 2 | 3

export const STRENGTH_LABEL: Record<Strength, string> = {
  0: 'Too short',
  1: 'Weak',
  2: 'Fair',
  3: 'Strong',
}

/**
 * A rough guide, not a guarantee: length counts most, then the mix of character kinds.
 * A password of one repeated character never scores above weak.
 */
export function passwordStrength(password: string): Strength {
  if (password.length < 8) return 0
  if (new Set(password).size <= 2) return 1
  let points = 0
  if (password.length >= 12) points++
  if (password.length >= 16) points++
  if (/[a-z]/.test(password) && /[A-Z]/.test(password)) points++
  if (/\d/.test(password)) points++
  if (/[^A-Za-z0-9]/.test(password)) points++
  return points <= 1 ? 1 : points <= 3 ? 2 : 3
}
