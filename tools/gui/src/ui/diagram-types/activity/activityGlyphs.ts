/**
 * The glyphs a canvas draws beside the activity diagram's own kinds in its menus and Shapes panel (16 × 16, stroked in
 * the current colour), registered with `ui/lib/canvasGlyphs.ts`.
 */
import type { GlyphProvider } from '../../lib/canvasGlyphs'

const GLYPHS: Readonly<Record<string, string>> = {
  swimlane: '<path d="M2.5 2v12M8 2v12M13.5 2v12"/><path d="M2.5 4.5h11"/>',
  action: '<rect x="2" y="4.5" width="12" height="7" rx="3"/>',
  decision: '<path d="M8 2.5l5.5 5.5L8 13.5 2.5 8z"/>',
  switch: '<path d="M4.5 4.5h7l2.5 3.5-2.5 3.5h-7L2 8z"/>',
  fork: '<path d="M2.5 8h11" stroke-width="2.5"/><path d="M5 8v5M11 8v5M8 3v5"/>',
  end: '<circle cx="8" cy="8" r="5"/><circle cx="8" cy="8" r="2.5" fill="currentColor"/>',
  object_node: '<rect x="2.5" y="4.5" width="11" height="7"/>',
  partition: '<rect x="2" y="3" width="12" height="10"/><path d="M2 6h5l1-1.5V3"/>',
  interruptible_region: '<rect x="2" y="3" width="12" height="10" rx="2" stroke-dasharray="2 1.5"/>'
    + '<path d="M9 6l-2 2.5h2.5L7.5 11"/>',
}

export const activityGlyphs: GlyphProvider = (kind) => GLYPHS[kind] ?? null
