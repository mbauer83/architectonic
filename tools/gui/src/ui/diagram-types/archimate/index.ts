import { registerGlyphProvider } from '../../lib/canvasGlyphs'
import { archimateGlyphOf } from '../../lib/glyphKey'

/** ArchiMate's contribution to the shared canvas: the glyph of each element type it draws. */
export function register(): void {
  registerGlyphProvider(archimateGlyphOf)
}
