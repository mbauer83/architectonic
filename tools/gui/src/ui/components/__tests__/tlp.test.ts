import { describe, it, expect } from 'vitest'
import { TLP_LEVELS, canonicalTlp, isUnrestricted, tlpColor, tlpRank } from '../tlp'

describe('tlpColor', () => {
  it('maps each TLP level to a distinct colour (not a single red)', () => {
    const white = tlpColor('TLP:WHITE')
    const green = tlpColor('TLP:GREEN')
    const amber = tlpColor('TLP:AMBER')
    const red = tlpColor('TLP:RED')
    const colours = new Set([white, green, amber, red])
    expect(colours.size).toBe(4)
    expect(red).toBe('#dc2626')
    expect(green).toBe('#15803d')
    expect(amber).toBe('#b45309')
  })

  it('treats CLEAR like WHITE and is case-insensitive', () => {
    expect(tlpColor('TLP:CLEAR')).toBe(tlpColor('TLP:WHITE'))
    expect(tlpColor('tlp:red')).toBe('#dc2626')
  })

  it('falls back to neutral grey for unknown/empty values', () => {
    expect(tlpColor(undefined)).toBe('#475569')
    expect(tlpColor('')).toBe('#475569')
    expect(tlpColor('bogus')).toBe('#475569')
  })
})

describe('the TLP 2.0 levels', () => {
  it('are offered least sensitive first, with AMBER+STRICT between AMBER and RED', () => {
    expect(TLP_LEVELS).toEqual(['TLP:CLEAR', 'TLP:GREEN', 'TLP:AMBER', 'TLP:AMBER+STRICT', 'TLP:RED'])
  })

  it('read TLP:WHITE, the 1.0 name, as TLP:CLEAR, and leave every other level alone', () => {
    expect(canonicalTlp('TLP:WHITE')).toBe('TLP:CLEAR')
    expect(canonicalTlp('TLP:AMBER+STRICT')).toBe('TLP:AMBER+STRICT')
  })

  it('call CLEAR and WHITE unrestricted, and nothing else', () => {
    expect(isUnrestricted('TLP:WHITE')).toBe(true)
    expect(isUnrestricted('TLP:CLEAR')).toBe(true)
    expect(isUnrestricted(null)).toBe(true)
    expect(isUnrestricted('TLP:GREEN')).toBe(false)
  })
})

describe('a level’s rank', () => {
  it('orders the levels least sensitive first, reads TLP:WHITE as TLP:CLEAR, and knows no other name', () => {
    expect(tlpRank('TLP:GREEN')).toBeLessThan(tlpRank('TLP:AMBER'))
    expect(tlpRank('TLP:WHITE')).toBe(tlpRank('TLP:CLEAR'))
    expect(tlpRank('tlp:red')).toBe(TLP_LEVELS.length - 1)
    expect(tlpRank('bogus')).toBe(-1)
  })
})
