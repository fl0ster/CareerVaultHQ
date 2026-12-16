/** First-page previews of the sample CV in every theme, by theme key (regenerate them with
 * `scripts/cv-themes/render_samples.py --previews`). A theme without one shows none. */
const previews = import.meta.glob<string>('./themes/*.jpg', { eager: true, import: 'default', query: '?url' })

export function themePreview(key: string): string | undefined {
  return previews[`./themes/${key}.jpg`]
}
