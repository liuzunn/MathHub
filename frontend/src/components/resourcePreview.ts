export type PreviewTarget = { id: number; title: string; mimeType: string | null }

/** Formats the browser can render inline without a plugin. Mirrors the backend preview allow-list. */
export function isPreviewable(mimeType: string | null | undefined): boolean {
  const mime = mimeType ?? ''
  return mime === 'application/pdf' || mime === 'image/png' || mime === 'image/jpeg' || mime === 'image/webp'
}
