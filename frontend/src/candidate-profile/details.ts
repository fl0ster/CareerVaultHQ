import { WORK_MODES } from '../applications/api.ts'
import { type CandidateDetails, type CandidateDetailsInput, candidateDetailsApi, DEFAULT_GROWTH_REACH, type LanguageEntry } from './api.ts'
import { loadCandidateDetails, setCandidateDetails } from './store.ts'

export const EMPTY_LANGUAGE: LanguageEntry = { language: '', level: '' }

/** The saved details as the input `PUT /api/candidate-details` takes (blank when none). */
export function toDetailsInput(details: CandidateDetails | null): CandidateDetailsInput {
  return {
    first_name: details?.first_name ?? '',
    last_name: details?.last_name ?? '',
    email: details?.email ?? '',
    phone: details?.phone ?? '',
    website: details?.website ?? '',
    github: details?.github ?? '',
    linkedin: details?.linkedin ?? '',
    location: details?.location ?? '',
    country: details?.country ?? '',
    growth_reach: details?.growth_reach ?? DEFAULT_GROWTH_REACH,
    // Kept in the WORK_MODES order so a re-checked box does not make the draft look dirty.
    work_modes: WORK_MODES.map((m) => m.key).filter((m) => details?.work_modes.includes(m) ?? true),
    photo: details?.photo ?? '',
    languages: details?.languages.map((l) => ({ ...EMPTY_LANGUAGE, ...l })) ?? [],
  }
}

/** Longest side of the stored picture; the menu shows it at 40px, the form at 96px. */
const PHOTO_SIZE = 256

/** Reads an image file and returns it centre-cropped to a square and scaled down, as a JPEG data URL. */
export async function toPhoto(file: File): Promise<string> {
  const bitmap = await createImageBitmap(file)
  const side = Math.min(bitmap.width, bitmap.height)
  const size = Math.min(PHOTO_SIZE, side)
  const canvas = document.createElement('canvas')
  canvas.width = size
  canvas.height = size
  const ctx = canvas.getContext('2d')
  if (!ctx) throw new Error('Your browser cannot process images')
  ctx.drawImage(bitmap, (bitmap.width - side) / 2, (bitmap.height - side) / 2, side, side, 0, 0, size, size)
  bitmap.close()
  return canvas.toDataURL('image/jpeg', 0.88)
}

/** Saves a new profile picture (`''`: none) at once, keeping every other detail as saved. */
export async function savePhoto(photo: string): Promise<void> {
  const details = await loadCandidateDetails()
  setCandidateDetails(await candidateDetailsApi.save({ ...toDetailsInput(details), photo }))
}
