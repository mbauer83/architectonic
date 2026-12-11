/**
 * Undo and Redo on a structure canvas name their step as the ArchiMate session names its own (`stepName`, sketch
 * 01·6): what the step added to the list of changes — the first row and how many more — so a step that created a
 * missing prerequisite with the thing asked for says both, and Redo names the step it would do again.
 */
import { describe, expect, it } from 'vitest'
import { Effect } from 'effect'
import { shallowRef } from 'vue'
import type { ModelService } from '../../../application/ModelService'
import type { DiagramDetail } from '../../../domain/schemas/diagrams'
import type { PartCommand } from '../../../ports/diagramWriteBodies'
import { redoTitle, undoTitle } from '../../../domain/layout/sessionSteps'
import { useStructureEditing } from '../useStructureEditing'

const detail = {
  artifact_id: 'SEQ@1.a.flow', name: 'Flow', diagram_type: 'sequence', revision: 'r1',
  entity_ids_used: [], connection_ids_used: [], diagram_entities: {},
} as unknown as DiagramDetail

const service = {
  getDiagramTypeStructure: () => Effect.succeed({ arrangement: 'ordinal', kinds: ['lifeline', 'message'], facets: [] }),
  getDiagramTypeUiConfig: () => Effect.fail(new Error('none')),
  previewDiagramParts: () => Effect.succeed({
    diagram_entities: {}, svg: '<svg/>', warnings: [], findings: [], refusal: null,
  }),
} as unknown as Pick<ModelService, 'getDiagramTypeStructure' | 'getDiagramTypeUiConfig' | 'patchDiagram'
  | 'previewDiagramParts' | 'createDiagram' | 'deleteDiagram'>

const create = (node: string, kind: string, label: string): PartCommand =>
  ({ op: 'diagram.part.create', node, kind, fields: { label } })

describe('naming the steps of a structure canvas session', () => {
  it('names the step Undo takes back by what it added, the first row and how many more', async () => {
    const session = useStructureEditing(service, shallowRef(detail), () => {})
    await session.open()
    expect(session.undoStep.value).toBeNull()

    session.apply([create('a', 'lifeline', 'Alice')])
    session.apply([create('b', 'lifeline', 'Bob'), create('m', 'message', 'hello')])

    expect(session.undoStep.value).toBe('Add lifeline “Bob” and 1 more')
    expect(undoTitle(session.undoStep.value)).toBe('Undo: Add lifeline “Bob” and 1 more (Ctrl+Z)')
  })

  it('names the step Redo would do again, and none once there is nothing to redo', async () => {
    const session = useStructureEditing(service, shallowRef(detail), () => {})
    await session.open()
    session.apply([create('a', 'lifeline', 'Alice')])
    expect(session.redoStep.value).toBeNull()
    expect(redoTitle(session.redoStep.value)).toBe('Nothing to redo')

    session.undo()

    expect(session.redoStep.value).toBe('Add lifeline “Alice”')
    expect(session.undoStep.value).toBeNull()
  })
})

describe('a step that says what it did', () => {
  const move = (link: string, source: string, target: string): readonly PartCommand[] => [
    { op: 'diagram.part.disconnect', link: `${link}-old` },
    { op: 'diagram.part.connect', link, connection: 'step-flow', source, target },
  ]

  it('is one row of the change list in its own words, however many commands it takes (AC-29, CC-B13)', async () => {
    const session = useStructureEditing(service, shallowRef(detail), () => {})
    await session.open()

    session.apply([...move('f1', 'a', 'b'), ...move('f2', 'b', 'c'), ...move('f3', 'c', 'd')],
      '‘Check’ after ‘Report’ — the flow is joined where it left')

    expect(session.changes.value.map((row) => row.text)).toEqual(
      ['‘Check’ after ‘Report’ — the flow is joined where it left'])
    expect(session.undoStep.value).toBe('‘Check’ after ‘Report’ — the flow is joined where it left')
  })

  it('keeps its words through Undo and Redo, and a step without them is named by its commands', async () => {
    const session = useStructureEditing(service, shallowRef(detail), () => {})
    await session.open()
    session.apply(move('f1', 'a', 'b'), 'into You — same place in the flow')
    session.apply([create('a', 'lifeline', 'Alice')])

    session.undo()
    session.undo()
    session.redo()

    expect(session.changes.value.map((row) => row.text)).toEqual(['Into You — same place in the flow'])
    expect(session.redoStep.value).toBe('Add lifeline “Alice”')
  })
})

describe('judging the steps a menu offers (AC-17)', () => {
  it('asks once, on top of the session, and says each entry\'s warning by its code and first sentence', async () => {
    const asked: unknown[] = []
    const judging = { ...service, previewDiagramParts: (_id: string, body: unknown) => {
      asked.push(body)
      return Effect.succeed({ diagram_entities: {}, svg: '<svg/>', warnings: [], findings: [], refusal: null,
        loose_ends: [], judged: [
          { key: '0', refused: false, findings: [{ code: 'W049', severity: 'warning', subjects: ['w'], stored: false,
            message: 'Steps w, a form a returning flow the drawing cannot express: it crosses lanes. It is drawn …' }] },
          { key: '1', refused: false, findings: [{ code: 'W446', severity: 'warning', subjects: ['w'],
            stored: false, message: 'A step has no way in.' }] }] })
    } } as unknown as typeof service
    const session = useStructureEditing(judging, shallowRef(detail), () => {})
    await session.open()
    session.apply([create('a', 'lifeline', 'Alice')])
    const offered = [create('b', 'lifeline', 'Bob'), create('c', 'lifeline', 'Carol')]

    const warned = await session.judgeEntries(offered.map((command) => ({ kind: 'lifeline', label: '',
      commands: [command] })), ['W049'])

    expect(warned).toEqual(['W049 · Steps w, a form a returning flow the drawing cannot express: it crosses lanes.',
      null])
    expect(asked.at(-1)).toMatchObject({ commands: [create('a', 'lifeline', 'Alice')], candidates: [
      { key: '0', commands: [offered[0]] }, { key: '1', commands: [offered[1]] }] })
  })
})
