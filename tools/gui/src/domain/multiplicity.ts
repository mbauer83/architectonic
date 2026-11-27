/**
 * A UML multiplicity — `n`, `n..m`, `n..*` or `*` — read once on the client, as `src/domain/multiplicity.py`
 * reads it on the server: the lower bound non-negative and the upper not below it (UML 2.5.1 §7.8.8).
 *
 * The two connection forms each kept a pattern of their own, which accepted `5..2` that the write path
 * refuses. Both readers are held to `tests/fixtures/multiplicities.json`.
 */

export interface MultiplicityBounds {
  lower: number
  /** null is `*`. */
  upper: number | null
}

const FORM = /^(?:(\d+)(?:\.\.(\d+|\*))?|(\*))$/

/** The bounds `text` states, or null where it is not a multiplicity (or its upper is below its lower). */
export function parseMultiplicity(text: string): MultiplicityBounds | null {
  const match = FORM.exec(text.trim())
  if (match === null) return null
  const [, lowerText, upperText, many] = match
  if (many !== undefined) return { lower: 0, upper: null }
  const lower = Number(lowerText)
  if (upperText === undefined) return { lower, upper: lower }
  const upper = upperText === '*' ? null : Number(upperText)
  return upper === null || upper >= lower ? { lower, upper } : null
}

/** What a form says under a multiplicity field: nothing for an empty or valid entry. */
export function multiplicityProblem(text: string): string {
  return text.trim() && parseMultiplicity(text) === null ? 'Use n, n..m (m not below n), n..*, or *' : ''
}
