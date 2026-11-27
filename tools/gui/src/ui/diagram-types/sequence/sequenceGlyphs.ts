/**
 * The glyphs a canvas draws beside the sequence diagram's own kinds in its menus and Shapes panel (16 × 16, stroked
 * in the current colour), registered with `ui/lib/canvasGlyphs.ts`.
 */
import type { GlyphProvider } from '../../lib/canvasGlyphs'

const GLYPHS: Readonly<Record<string, string>> = {
  lifeline: '<rect x="4" y="1.5" width="8" height="4" rx="1"/><path d="M8 5.5v9" stroke-dasharray="1.5 1.5"/>',
  message: '<path d="M2 8h11"/><path d="M10 5l3 3-3 3"/>',
  note: '<path d="M3 2.5h7l3 3v8H3z"/><path d="M10 2.5v3h3"/>',
  grouping: '<rect x="2" y="3" width="12" height="10"/><path d="M2 6h5l1-1.5V3"/>',
  interaction_use: '<rect x="2" y="3" width="12" height="10"/><path d="M2 6.5h4.5l1-1.5V3"/><path d="M6 10h4"/>',
  participant_box: '<rect x="1.5" y="2.5" width="13" height="11" stroke-dasharray="2 1.5"/>'
    + '<rect x="4" y="5" width="3" height="2"/><rect x="9" y="5" width="3" height="2"/>',
  divider: '<path d="M1.5 6.5h13M1.5 9.5h13"/>',
  delay: '<path d="M8 2v2.5M8 6.5v3M8 11.5V14" />',
}

export const sequenceGlyphs: GlyphProvider = (kind) => GLYPHS[kind] ?? null
