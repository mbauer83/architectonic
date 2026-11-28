/**
 * What holds a canvas session's Save (CC-B8, CC-B14, AC-26): loose ends and the errors the session introduced; never a
 * finding the stored diagram already had, a warning or an advice.
 */
import { describe, expect, it } from 'vitest'
import type { DiagramPartFinding } from '../schemas/diagramParts'
import { saveHold } from '../sessionBlocking'

const finding = (code: string, severity: DiagramPartFinding['severity'], stored: boolean): DiagramPartFinding =>
  ({ code, severity, stored, subjects: ['x'], message: `${code} said` })
const named = (node: string) => node.toUpperCase()

describe('what holds Save', () => {
  it('counts the loose ends in its hint and lists each, numbered as the stubs are', () => {
    expect(saveHold(['x', 'y'], [], named)).toEqual({ hint: '2 loose ends — reconnect them or undo',
      rows: ['Loose end 1: X has lost its flow', 'Loose end 2: Y has lost its flow'] })
  })

  it('holds for an error the session introduced, never for a stored one, a warning or an advice (Q3)', () => {
    const findings = [finding('E1', 'error', false), finding('E2', 'error', true), finding('W050', 'warning', false),
      finding('A450', 'advice', false)]

    expect(saveHold([], findings, named)).toEqual({ hint: '1 problem to fix before saving', rows: ['E1 · E1 said'] })
    expect(saveHold([], findings.slice(1), named)).toBeNull()
  })
})
