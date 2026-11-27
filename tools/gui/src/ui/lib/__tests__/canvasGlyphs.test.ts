/** A kind is drawn with its owner's glyph, and with the neutral one where no type claims it. */
import { describe, expect, it } from 'vitest'
import { NEUTRAL_GLYPH, glyphMarkupFor, registerGlyphProvider } from '../canvasGlyphs'
import { archimateGlyphOf } from '../glyphKey'

describe('the glyph a canvas draws for a kind', () => {
  it('is the neutral box until a type claims the kind', () => {
    expect(glyphMarkupFor('a-kind-nobody-owns')).toBe(NEUTRAL_GLYPH)
  })

  it('is the owning type\'s glyph once its provider is registered, and only for its own kinds', () => {
    registerGlyphProvider(archimateGlyphOf)

    expect(glyphMarkupFor('application-component')).toBe(archimateGlyphOf('application-component'))
    expect(glyphMarkupFor('applicationComponent')).toBe(archimateGlyphOf('application-component'))
    expect(glyphMarkupFor('a-kind-nobody-owns')).toBe(NEUTRAL_GLYPH)
  })

  it('lets the first type that knows a kind draw it', () => {
    registerGlyphProvider((kind) => (kind === 'lane-like' ? '<path d="M1 1"/>' : null))

    expect(glyphMarkupFor('lane-like')).toBe('<path d="M1 1"/>')
  })
})
