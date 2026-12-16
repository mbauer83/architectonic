/**
 * A candidate sketched on its own picture records what the canvas does: a model element put on it is a
 * reference the candidate reads over, *Remove from view* takes the reference away, and Undo writes the
 * candidate back to what it held. Its picture is read from the candidate, never from a diagram.
 */
import { Effect } from 'effect'
import { describe, expect, it } from 'vitest'
import type { ModelService } from '../../application/ModelService'
import type { PictureContext } from '../../domain'
import type { Extent } from '../../domain/layout/geometry'
import { SHAPE_DRAWING } from '../../domain/layout/__tests__/canvasDrawingFixtures'
import type { LayoutGeometry } from '../../domain/schemas/diagramLayoutGeometry'
import type { CanvasCommand, GeometryComposition } from '../../ports/diagramWriteBodies'
import { useCandidateEditing } from './useCandidateEditing'

const at = (left: number, top: number, right: number, bottom: number): Extent => ({ left, top, right, bottom })
const element = (alias: string, key: string, extent: Extent) => ({
  alias, key, label: alias, extent, inside: undefined, words: [], outside_label: undefined, drawing: SHAPE_DRAWING,
})
const picture = (...elements: ReturnType<typeof element>[]): LayoutGeometry => ({
  artifact_id: '', name: 'Naive', canvas: at(0, 0, 600, 400), backdrop: [],
  surround: { drawn: at(0, 0, 0, 0), parts: [] }, elements, boxes: [], relations: [],
})
const LEDGER = element('L', 'APP@1.ledger', at(20, 40, 120, 80))
const START = { diagram_type: 'archimate-layered', name: 'Naive', entity_ids: [], connection_ids: [] }

/** A server holding one candidate that reads over nothing yet; every write it is sent is kept. */
const fakeServer = () => {
  const calls: string[] = []
  let record: Record<string, unknown> = { id: 'CAND@1.n', scope: [], changes: { operations: [] } }
  let version = 0
  const answer = () => Effect.succeed({ record, version: `v${version}` })
  const svc = {
    readCandidate: () => answer(),
    getDiagramTypeStructure: () => Effect.succeed({ kinds: [], facets: [] }),
    compareCandidate: () => Effect.succeed({
      candidate: 'CAND@1.n', base: 'model', stack: [], standing: [], diff: [],
      view: { entities: [{ id: 'APP@1.ledger', fields: { name: 'Ledger' } }], connections: [] },
    }),
    readCandidatePicture: () => { calls.push('read picture'); return Effect.succeed(picture()) },
    previewCandidatePicture: (_id: string, composition: { entity_ids: readonly string[] }) => {
      calls.push(`preview ${composition.entity_ids.join(',')}`)
      return Effect.succeed(picture(...composition.entity_ids.includes('APP@1.ledger') ? [LEDGER] : []))
    },
    drawCandidatePictureShapes: () => Effect.succeed([]),
    editCandidate: (_id: string, basedOn: string, patch: Record<string, unknown>) => {
      calls.push(`edit ${basedOn} ${JSON.stringify(patch.scope)}`)
      record = { ...record, ...patch }
      version += 1
      return answer()
    },
    readLayoutGeometry: () => Effect.die('a candidate reads no diagram'),
    previewLayoutGeometry: () => Effect.die('a candidate reads no diagram'),
  } as unknown as ModelService
  return { svc, calls, scope: () => record.scope }
}

const settled = () => new Promise((resolve) => setTimeout(resolve, 30))

describe('useCandidateEditing', () => {
  it('records a model element put on the picture as a reference, and Remove from view takes it away', async () => {
    const server = fakeServer()
    const editing = useCandidateEditing(server.svc, () => START, () => 'CAND@1.n', () => undefined, () => null)
    expect(await editing.open()).toBe(true)
    expect(server.calls).toEqual(['read picture'])

    await editing.add('APP@1.ledger', 'Ledger', 'application-component')
    expect(server.scope()).toEqual(['APP@1.ledger'])
    expect(server.calls).toContain('preview APP@1.ledger')

    editing.remove(['L'])
    await settled()
    expect(server.scope()).toEqual([])
  })

  it('composes over what its start states once that picture is read, so the boxes it was read with stay', async () => {
    const server = fakeServer()
    const composed: unknown[] = []
    const svc = {
      ...server.svc,
      previewCandidatePicture: (id: string, composition: GeometryComposition) => {
        composed.push(composition)
        return server.svc.previewCandidatePicture(id, composition)
      },
    } as unknown as ModelService
    const boxes = [{ label: 'Application Components', 'entity-ids': [], rule: { type: 'application-component' } }]
    const starts: (LayoutGeometry | null)[] = []
    const editing = useCandidateEditing(svc, (start) => {
      starts.push(start)
      return start ? { ...START, authored_groupings: boxes } : START
    }, () => 'CAND@1.n', () => undefined, () => null)
    await editing.open()
    await editing.add('APP@1.ledger', 'Ledger', 'application-component')

    expect(starts).toContainEqual(picture())
    expect(composed).toEqual([expect.objectContaining({ authored_groupings: boxes })])
  })

  it('answers the relation a line draws from the context of the candidate picture, as a diagram session does', async () => {
    const server = fakeServer()
    const drawn = { ...picture(LEDGER), relations: [{ index: 0, key: 'K', source: 'L', target: 'L' }] }
    const svc = { ...server.svc, readCandidatePicture: () => Effect.succeed(drawn) } as unknown as ModelService
    const context = { connections: [{ edge_key: 'K', artifact_id: 'APP@1.ledger---APP@1.ledger@@archimate-flow' }] }
    const editing = useCandidateEditing(
      svc, () => START, () => 'CAND@1.n', () => undefined, () => context as unknown as PictureContext,
    )
    await editing.open()

    expect(editing.relationAt(0)?.artifact_id).toBe('APP@1.ledger---APP@1.ledger@@archimate-flow')
    expect(editing.relationAt(1)).toBeNull()
  })

  it('writes the references back when Undo takes a step back', async () => {
    const server = fakeServer()
    const editing = useCandidateEditing(server.svc, () => START, () => 'CAND@1.n', () => undefined, () => null)
    await editing.open()
    await editing.add('APP@1.ledger', 'Ledger', 'application-component')
    expect(server.scope()).toEqual(['APP@1.ledger'])

    editing.session.undo()
    await settled()
    expect(server.scope()).toEqual([])
  })

  it('takes a step the candidate refuses back off the picture, with nothing to redo, and says why', async () => {
    const server = fakeServer()
    const svc = {
      ...server.svc,
      recordOperation: () => Effect.fail(new Error('a new entity states its group')),
    } as unknown as ModelService
    const editing = useCandidateEditing(svc, () => START, () => 'CAND@1.n', () => undefined, () => null)
    await editing.open()

    const created: CanvasCommand = {
      op: 'model.element.create', artifact_id: 'GOL@1.new.goal', artifact_type: 'goal', name: 'Goal', group: '',
    }
    expect(await editing.propose(created)).toBe(false)

    expect(editing.session.state.value?.commands ?? []).toEqual([])
    expect(editing.session.history.value).toEqual([])
    expect(editing.session.future.value).toEqual([])
    expect(editing.error.value).toContain('a new entity states its group')
  })

  it('leaves a later step drawn when an earlier one is refused after it was taken', async () => {
    const server = fakeServer()
    let refuse: (reason: Error) => void = () => undefined
    const svc = {
      ...server.svc,
      recordOperation: () => Effect.promise(() => new Promise<never>((_, reject) => { refuse = reject })),
    } as unknown as ModelService
    const editing = useCandidateEditing(svc, () => START, () => 'CAND@1.n', () => undefined, () => null)
    await editing.open()
    const created: CanvasCommand = {
      op: 'model.element.create', artifact_id: 'GOL@1.new.goal', artifact_type: 'goal', name: 'Goal', group: 'p',
    }
    const recording = editing.propose(created)
    await settled()
    // Queued behind the record still in flight, as every write is.
    const adding = editing.add('APP@1.ledger', 'Ledger', 'application-component')
    await settled()
    const later = editing.session.state.value
    refuse(new Error('refused'))

    expect(await recording).toBe(false)
    await adding
    expect(editing.session.state.value).toBe(later)
    expect(editing.error.value).toContain('refused')
  })
})
