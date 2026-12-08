/**
 * What a download menu offers: a picture as SVG or PNG, and — for a stored diagram whose type allows it — the
 * portable file, one HTML document holding the picture and its reader, which reads without a backend.
 */
export type DownloadFormat = 'svg' | 'png' | 'html'

export const DOWNLOAD_FORMAT_LABELS: Readonly<Record<DownloadFormat, string>> = {
  svg: 'SVG',
  png: 'PNG',
  html: 'Portable file (HTML)',
}

/** A picture's two formats: what every surface showing a picture offers. */
export const PICTURE_FORMATS = ['svg', 'png'] as const
