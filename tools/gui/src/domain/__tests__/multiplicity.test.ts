/**
 * The client reads a multiplicity as the server does: both readers are held to
 * `tests/fixtures/multiplicities.json` (the Python side by `tests/domain/test_multiplicity_readers_agree.py`).
 */
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { type MultiplicityBounds, multiplicityProblem, parseMultiplicity } from '../multiplicity'

const { cases } = JSON.parse(
  readFileSync(fileURLToPath(new URL('../../../../../tests/fixtures/multiplicities.json', import.meta.url)), 'utf-8'),
) as { cases: { text: string; bounds: MultiplicityBounds | null }[] }

describe('a multiplicity, as the server reads it', () => {
  it.each(cases)('reads "$text"', ({ text, bounds }) => {
    expect(parseMultiplicity(text)).toEqual(bounds)
  })

  it('says nothing under an empty field, and what is wrong under an invalid one', () => {
    expect(multiplicityProblem('')).toBe('')
    expect(multiplicityProblem('0..1')).toBe('')
    expect(multiplicityProblem('5..2')).not.toBe('')
  })
})
