/**
 * The glyphs a canvas draws beside the data-type diagram's kinds in its menus and Shapes panel (16 × 16, stroked in
 * the current colour), registered with `ui/lib/canvasGlyphs.ts`: each classifier kind, a package, a field, a literal
 * and an n-ary association.
 */
import type { GlyphProvider } from '../../lib/canvasGlyphs'

const CARD = '<rect x="2" y="2.5" width="12" height="11" rx="1"/><path d="M2 6h12"/>'

const GLYPHS: Readonly<Record<string, string>> = {
  classifier: CARD,
  class: `${CARD}<path d="M4.5 8.5h7M4.5 11h5"/>`,
  datatype: `${CARD}<path d="M5 8.5h6"/><rect x="5.5" y="9.5" width="5" height="2.5"/>`,
  enumeration: `${CARD}<path d="M4.5 8.5h1M7 8.5h4.5M4.5 11h1M7 11h4.5"/>`,
  primitive: '<rect x="2" y="4.5" width="12" height="7" rx="1"/>',
  interface: '<circle cx="8" cy="5" r="3"/><path d="M8 8v6"/>',
  package: '<path d="M2 5h12v8.5H2z"/><path d="M2 5V2.5h5L8 5"/>',
  attribute: '<path d="M3 5h10M3 8h10M3 11h6"/>',
  literal: '<path d="M3 5h2M7 5h6M3 8h2M7 8h6M3 11h2M7 11h4"/>',
  association_node: '<path d="M8 3l5 5-5 5-5-5z"/><path d="M8 3V1M13 8h2M3 8H1"/>',
  generalization_set: '<path d="M8 3l3 4H5z"/><path d="M8 7v6M4 13h8"/>',
}

export const datatypeGlyphs: GlyphProvider = (kind) => GLYPHS[kind] ?? null
