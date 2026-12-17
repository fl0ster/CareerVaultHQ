const API = '/api/account'

/** Row counts per table, keyed like the archive's `data/<table>.json` files (`jobs`: the jobs applied to). */
export type TableCounts = Record<string, number>

export type RestorePreview = {
  exported_at: string | null
  app_version: string | null
  /** What the archive holds. */
  incoming: TableCounts
  /** What the account holds now, which a restore replaces. */
  current: TableCounts
}

async function parse<T>(res: Response): Promise<T> {
  if (res.ok) return (await res.json()) as T
  let message = `HTTP ${res.status}`
  try {
    const detail = (await res.json())?.detail
    if (typeof detail === 'string') message = detail
  } catch {
    /* non-JSON error body, keep the HTTP status message */
  }
  throw new Error(message)
}

function upload(path: string, file: File): Promise<Response> {
  const body = new FormData()
  body.append('file', file)
  return fetch(`${API}${path}`, { method: 'POST', body })
}

export const accountApi = {
  /** The whole account as a ZIP archive, with the file name the server chose. */
  export: async (): Promise<{ blob: Blob; filename: string }> => {
    const res = await fetch(`${API}/export`)
    if (!res.ok) await parse(res)
    const match = /filename="([^"]+)"/.exec(res.headers.get('Content-Disposition') ?? '')
    return {
      blob: await res.blob(),
      filename: match?.[1] ?? 'careervault-export.zip',
    }
  },
  /** Checks the archive (a restore that is rolled back) and compares it with the account. */
  preview: (file: File) => upload('/import/preview', file).then((r) => parse<RestorePreview>(r)),
  /** Replaces the account's data with the archive's. */
  restore: (file: File) => upload('/import', file).then((r) => parse<{ restored: TableCounts }>(r)),
}
