/**
 * What holds a canvas session's Save (CC-B8, CC-B14, AC-26): the loose ends a deletion left — steps without the flow
 * they had, numbered as the picture numbers their stubs — and an error the session's own content introduced. A finding
 * the stored diagram already had never holds Save (Q3), and neither does a warning or an advice. Names no type.
 */
import type { DiagramPartFinding } from './schemas/diagramParts'

export interface SaveHold {
  /** The line beside the disabled Save: "2 loose ends — reconnect them or undo". */
  readonly hint: string
  /** The change list's *Blocking Save* rows, each one thing to fix. */
  readonly rows: readonly string[]
}

const plural = (count: number, noun: string): string => `${count} ${noun}${count === 1 ? '' : 's'}`

export const saveHold = (
  looseEnds: readonly string[], findings: readonly DiagramPartFinding[], named: (node: string) => string,
): SaveHold | null => {
  const introduced = findings.filter((one) => one.severity === 'error' && !one.stored)
  const rows = [
    ...looseEnds.map((end, index) => `Loose end ${index + 1}: ${named(end)} has lost its flow`),
    ...introduced.map((one) => `${one.code} · ${one.message}`),
  ]
  if (!rows.length) return null
  const hint = looseEnds.length
    ? `${plural(looseEnds.length, 'loose end')} — reconnect them or undo`
    : `${plural(introduced.length, 'problem')} to fix before saving`
  return { hint, rows }
}
