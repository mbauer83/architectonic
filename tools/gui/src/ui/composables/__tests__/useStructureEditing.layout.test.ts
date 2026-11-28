/**
 * A structure session on a type laid out freely (data-type, DT-28): its layout steps are steps of the one undo
 * history — asked of the server with the commands, counted as the one row "Layout changed", taken back by Undo,
 * stored by Save beside the commands — and a placement the server cannot draw is not taken. *Automatic layout* is
 * one step too. A type whose order is its layout asks nothing about layout.
 */
import { describe, expect, it, vi } from 'vitest'
import { Effect } from 'effect'
import { shallowRef } from 'vue'
import type { ModelService } from '../../../application/ModelService'
import type { DiagramDetail } from '../../../domain/schemas/diagrams'
import type { DiagramLayoutBreach } from '../../../domain/schemas/diagramParts'
import type { DiagramPartsPreviewBody, DiagramReplaceBody } from '../../../ports/diagramWriteBodies'
import { useStructureEditing } from '../useStructureEditing'

const detail = (diagramType: string) => ({
  artifact_id: 'DATATY@1.a.model', name: 'Model', diagram_type: diagramType, revision: 'r1',
  entity_ids_used: [], connection_ids_used: [], diagram_entities: {},
} as unknown as DiagramDetail)

const answer = (laidOut: boolean, breaches: readonly DiagramLayoutBreach[]) => ({
  diagram_entities: {}, svg: '<svg/>', warnings: laidOut ? [] : ['no route keeps every rule'], findings: [],
  refusal: null, loose_ends: [], judged: [], laid_out: laidOut, layout_breaches: breaches,
})

const serviceFor = (arrangement: string, laidOut = true,
  breaches: () => readonly DiagramLayoutBreach[] = () => []) => {
  const asked: DiagramPartsPreviewBody[] = []
  const saved: DiagramReplaceBody[] = []
  const service = {
    getDiagramTypeStructure: () => Effect.succeed({ kinds: ['classifier'], facets: [],
      arrangement: arrangement === 'ordinal' ? { arrangement, axes: { x: 'lifeline', y: 'message' } }
        : { arrangement } }),
    getDiagramTypeUiConfig: () => Effect.fail(new Error('none')),
    previewDiagramParts: (_id: string, body: DiagramPartsPreviewBody) => {
      asked.push(body)
      return Effect.succeed(answer(laidOut || !body.layout?.patch.elements, breaches()))
    },
    editDiagram: (_id: string, body: DiagramReplaceBody) => {
      saved.push(body)
      return Effect.succeed({ wrote: true, warnings: [] })
    },
  } as unknown as Pick<ModelService, 'getDiagramTypeStructure' | 'getDiagramTypeUiConfig' | 'editDiagram'
    | 'previewDiagramParts' | 'createDiagram' | 'deleteDiagram'>
  return { service, asked, saved }
}

const settle = () => new Promise((resolve) => setTimeout(resolve, 0))

describe('layout steps in a data-type session', () => {
  it('asks the server to draw the placement, and counts it as the one row "Layout changed"', async () => {
    const { service, asked } = serviceFor('free')
    const session = useStructureEditing(service, shallowRef(detail('datatype')), () => {})
    await session.open()

    session.apply([], 'Move Tag', { kind: 'place', elements: { tag: { x: 600, y: 400 } } })
    session.apply([], 'Move Tag', { kind: 'place', elements: { tag: { x: 610, y: 400 } } })
    await settle()

    expect(asked.at(-1)?.layout).toEqual({ patch: { elements: { tag: { value: { x: 610, y: 400 } } } },
      automatic: false })
    expect(session.changes.value).toEqual([{ key: 'layout', text: 'Layout changed' }])
    expect(session.undoStep.value).toBe('Arranged: Move Tag')
  })

  it('takes a placement back with Undo, and returns to automatic as one step', async () => {
    const { service, asked } = serviceFor('free')
    const session = useStructureEditing(service, shallowRef(detail('datatype')), () => {})
    await session.open()
    session.apply([], 'Move Tag', { kind: 'place', elements: { tag: { x: 600, y: 400 } } })
    session.undo()
    await settle()
    expect(session.changes.value).toEqual([])

    session.automatic()
    await settle()

    expect(asked.at(-1)?.layout).toEqual({ patch: {}, automatic: true })
    expect(session.undoStep.value).toBe('Return to automatic layout')
  })

  it('stores the layout beside the commands at Save', async () => {
    const { service, saved } = serviceFor('free')
    const session = useStructureEditing(service, shallowRef(detail('datatype')), () => {})
    await session.open()
    session.apply([], 'Move Tag', { kind: 'place', elements: { tag: { x: 600, y: 400 } } })

    expect(await session.save()).toBe(true)

    expect(saved[0]).toMatchObject({ commands: [], layout_automatic: false,
      layout_patch: { elements: { tag: { value: { x: 600, y: 400 } } } } })
  })

  it('shows a breach a move brings without Check layout, and every breach with it', async () => {
    const had: DiagramLayoutBreach = { defect: 'a relation drawn through text', nodes: ['doc'], areas: [] }
    const brought: DiagramLayoutBreach = { defect: 'two shapes drawn over each other',
      nodes: ['frontmatter', 'artifact'], areas: [{ left: 1, top: 2, right: 3, bottom: 4 }] }
    let breaches = [had]
    const { service } = serviceFor('free', true, () => breaches)
    const session = useStructureEditing(service, shallowRef(detail('datatype')), () => {})
    await session.open()
    expect(session.shownBreaches.value).toEqual([])

    breaches = [had, brought]
    session.apply([], 'Move Frontmatter', { kind: 'place', elements: { frontmatter: { x: 600, y: 400 } } })
    await settle()
    expect(session.shownBreaches.value).toEqual([brought])

    session.toggleCheck()
    expect(session.shownBreaches.value).toEqual([had, brought])
  })

  it('does not take a placement the server cannot draw from its layout, and says why', async () => {
    const { service } = serviceFor('free', false)
    const session = useStructureEditing(service, shallowRef(detail('datatype')), () => {})
    await session.open()

    session.apply([], 'Move Tag', { kind: 'place', elements: { tag: { x: 5, y: 5 } } })
    await vi.waitFor(() => expect(session.error.value).toBe('Not possible: no route keeps every rule'))

    expect(session.canUndo.value).toBe(false)
  })
})

describe('a type whose order is its layout', () => {
  it('asks nothing about layout', async () => {
    const { service, asked } = serviceFor('ordinal')
    const session = useStructureEditing(service, shallowRef(detail('sequence')), () => {})
    await session.open()

    expect(asked.at(-1)).not.toHaveProperty('layout')
  })
})
