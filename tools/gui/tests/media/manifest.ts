/**
 * The provenance manifest beside the figures: one record per captured figure, saying how it was shot.
 *
 * A capture adds its record to what is already recorded. The figures are shot by more than one run —
 * the single-user backend for most, a deployment that serves accounts for the pages only it has, one
 * spec file alone while a figure is being worked on — and each run knows only its own captures. So no
 * run may decide what the others recorded.
 *
 * The writer used to start the file again at a run's first capture, which is right only for the one
 * run that shoots everything: `playwright test --project=media -g "one test"` left one record where
 * there had been thirty-six, with every figure still on disk.
 *
 * What a record is kept by is its figure. A record whose file is gone describes nothing and is
 * dropped at the next capture; a record whose file is there stays until that file is shot again.
 * `tests/architecture/test_media_provenance_is_complete.py` holds the other half: every record's
 * digest is the digest of the file it names, so a record carried from an earlier run is still true.
 */
import { createHash } from 'node:crypto'
import fs from 'node:fs'
import path from 'node:path'

export interface CaptureProvenance {
  test_name: string
  artifact_ids: readonly string[]
  viewpoint_slug?: string
  parameters?: Readonly<Record<string, string | readonly string[]>>
  synthetic_augmentation: boolean
}

export interface ManifestEntry extends Omit<CaptureProvenance, 'viewpoint_slug' | 'parameters'> {
  viewpoint_slug: string | null
  parameters: Readonly<Record<string, string | readonly string[]>>
  viewport: { width: 1440; height: 900; device_scale_factor: 2 }
  capture_tool_version: string
  output_path: string
  sha256: string
}

const MANIFEST = 'manifest.json'
const RECORDED_UNDER = 'docs/media/'

const fileNameOf = (entry: ManifestEntry): string => entry.output_path.slice(RECORDED_UNDER.length)

/**
 * The manifest after one capture: what was recorded for figures that are still there, with this
 * figure's record replaced, in the order of the paths.
 */
export const withCapture = (
  recorded: readonly ManifestEntry[],
  captured: ManifestEntry,
  figuresPresent: ReadonlySet<string>,
): ManifestEntry[] =>
  [
    ...recorded.filter((entry) =>
      entry.output_path !== captured.output_path && figuresPresent.has(fileNameOf(entry))),
    captured,
  ].sort((left, right) => left.output_path.localeCompare(right.output_path))

const recordedIn = (manifestPath: string): ManifestEntry[] =>
  fs.existsSync(manifestPath) ? JSON.parse(fs.readFileSync(manifestPath, 'utf8')) as ManifestEntry[] : []

/** Record the figure `fileName` of `mediaDir`, just written, as captured the way `provenance` says. */
export const recordCapture = (
  mediaDir: string,
  fileName: string,
  provenance: CaptureProvenance,
  captureToolVersion: string,
): void => {
  const manifestPath = path.join(mediaDir, MANIFEST)
  const captured: ManifestEntry = {
    ...provenance,
    viewpoint_slug: provenance.viewpoint_slug ?? null,
    parameters: provenance.parameters ?? {},
    viewport: { width: 1440, height: 900, device_scale_factor: 2 },
    capture_tool_version: captureToolVersion,
    output_path: `${RECORDED_UNDER}${fileName}`,
    sha256: createHash('sha256').update(fs.readFileSync(path.join(mediaDir, fileName))).digest('hex'),
  }
  const merged = withCapture(recordedIn(manifestPath), captured, new Set(fs.readdirSync(mediaDir)))
  fs.writeFileSync(manifestPath, `${JSON.stringify(merged, null, 2)}\n`)
}
