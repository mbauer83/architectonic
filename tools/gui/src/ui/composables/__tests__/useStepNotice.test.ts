/**
 * CC-B9: a deletion where nothing else changes is made at once and said in a notice with Undo; the notice's Undo takes
 * back that step and what followed it, and nothing once the step has left the history.
 */
import { describe, expect, it } from 'vitest'
import { Effect } from 'effect'
import { shallowRef } from 'vue'
import type { ModelService } from '../../../application/ModelService'
import type { DiagramDetail } from '../../../domain/schemas/diagrams'
import type { PartCommand } from '../../../ports/diagramWriteBodies'
import type { ToastAction } from '../../keys'
import { useStepNotice } from '../useStepNotice'
import { useStructureEditing } from '../useStructureEditing'

const detail = {
  artifact_id: 'DATATY@1.a.model', name: 'Model', diagram_type: 'datatype', revision: 'r1',
  entity_ids_used: [], connection_ids_used: [], diagram_entities: {},
} as unknown as DiagramDetail
const service = {
  getDiagramTypeStructure: () => Effect.succeed({ arrangement: 'free', kinds: ['classifier'], facets: [] }),
  getDiagramTypeUiConfig: () => Effect.fail(new Error('none')),
  previewDiagramParts: () => Effect.succeed({ diagram_entities: {}, svg: '<svg/>', warnings: [], findings: [],
    refusal: null }),
} as unknown as Pick<ModelService, 'getDiagramTypeStructure' | 'getDiagramTypeUiConfig' | 'patchDiagram'
  | 'previewDiagramParts' | 'createDiagram' | 'deleteDiagram'>
const remove = (node: string): readonly PartCommand[] => [{ op: 'diagram.part.remove', node }]

const opened = async () => {
  const session = useStructureEditing(service, shallowRef(detail), () => {})
  await session.open()
  const said: { words: string; action?: ToastAction }[] = []
  const notice = useStepNotice(session, (words, _type, _ms, action) => said.push({ words, action }))
  return { session, said, notice }
}

describe('a step said with Undo (CC-B9)', () => {
  it('says the step, and its Undo takes back that step and what followed it, which Redo does again', async () => {
    const { session, said, notice } = await opened()
    const first = remove('a')
    session.apply(remove('z'))
    session.apply(first)
    notice('A deleted.', first)
    session.apply(remove('b'))

    expect(said.map((one) => [one.words, one.action?.label])).toEqual([['A deleted.', 'Undo']])
    said[0].action?.run()
    expect(session.changes.value).toHaveLength(1)
    session.redo()
    expect(session.changes.value).toHaveLength(2)
  })

  it('does nothing once the step has left the history', async () => {
    const { session, said, notice } = await opened()
    const step = remove('a')
    session.apply(step)
    notice('A deleted.', step)
    session.undo()
    session.apply(remove('b'))

    said[0].action?.run()
    expect(session.changes.value).toHaveLength(1)
  })
})
