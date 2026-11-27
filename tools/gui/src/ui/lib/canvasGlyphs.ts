/**
 * The glyph a canvas draws beside a kind of element, supplied by the diagram type that owns the kind.
 *
 * The canvas core names no type (`tests/architecture/test_the_generic_core_names_no_diagram_type.py`): a menu,
 * picker or panel asks `glyphMarkupFor(kind)` and draws whatever the registered providers answer, or a neutral box
 * where none knows the kind. A type registers its provider from `ui/diagram-types/<type>/`.
 */

/** A type's glyph for one kind: inner SVG markup on a 16 × 16 viewBox, or null for a kind it does not own. */
export type GlyphProvider = (kind: string) => string | null

const providers: GlyphProvider[] = []

/** The neutral glyph a kind no provider knows is drawn with. */
export const NEUTRAL_GLYPH = '<rect x="2.5" y="3.5" width="11" height="9" rx="2"/>'

/** Add a type's glyphs; the first provider that knows a kind draws it. */
export const registerGlyphProvider = (provider: GlyphProvider): void => {
  if (!providers.includes(provider)) providers.push(provider)
}

/** The markup a kind is drawn with: its owner's glyph, else the neutral one. */
export const glyphMarkupFor = (kind: string): string =>
  providers.reduce<string | null>((found, provider) => found ?? provider(kind), null) ?? NEUTRAL_GLYPH
