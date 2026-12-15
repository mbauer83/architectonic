// @vitest-environment jsdom
/**
 * What a drop on an element is told (`useDropFeedback`, the input of `dropVerdict`). Dropped back on the element that
 * already holds it by a containment relation, it is that element's part: nothing is asked and nothing is refused.
 * And a read of the ontology that failed is no answer: it was kept as one, so a pair the ontology permits was refused
 * for the rest of the session with "the ontology permits no part-of relationship".
 */
import { describe, expect, it } from 'vitest'
import { computed, effectScope, ref } from 'vue'
import { Effect } from 'effect'
import type { ModelService } from '../../../application/ModelService'
import type { PictureContext } from '../../../domain'
import type { Extent } from '../../../domain/layout/geometry'
import { SHAPE_DRAWING } from '../../../domain/layout/__tests__/canvasDrawingFixtures'
import type { LayoutGeometry } from '../../../domain/schemas/diagramLayoutGeometry'
import type { CanvasCommand } from '../../../ports/diagramWriteBodies'
import { useArrangementSession } from '../useArrangementSession'
import type { DiagramEditing } from '../useDiagramEditing'
import { useDropFeedback } from '../useDropFeedback'

const WHOLE = 'APP@1.whole'
const PART = 'APP@2.part'
const COMPOSITION = `${WHOLE}---${PART}@@archimate-composition`

const at = (left: number, top: number, right: number, bottom: number): Extent => ({ left, top, right, bottom })
const element = (alias: string, key: string, extent: Extent) => ({
  alias, key, label: alias, extent, inside: undefined, words: [], outside_label: undefined, drawing: SHAPE_DRAWING,
})
const geometry: LayoutGeometry = {
  artifact_id: 'ARC@1.a.test', name: 'Test', canvas: at(0, 0, 700, 500), backdrop: [],
  surround: { drawn: { left: 0, top: 0, right: 0, bottom: 0 }, parts: [] },
  elements: [element('W', WHOLE, at(20, 40, 220, 160)), element('P', PART, at(400, 240, 500, 280))],
  boxes: [], relations: [],
}
const context = {
  entities: [], suggested_entities: [], connections: [],
  diagram: { diagram_type: 'archimate-layered', authored_groupings: [], connection_ids_used: [] },
} as unknown as PictureContext

const pair = { connection_types: ['archimate-composition', 'archimate-serving'], symmetric: [],
  relationship_kind_map: { 'archimate-composition': 'containment', 'archimate-serving': 'dependency' } }

/** The drop feedback over W and P, with the ontology's pair read failing the first *failures* times. */
const feedback = (options: { failures?: number; held?: readonly string[]; commands?: readonly CanvasCommand[] } = {}) => {
  let failures = options.failures ?? 0
  const svc = {
    listDiagramElementTypes: () => Effect.succeed([]),
    getOntologyPair: () => Effect.suspend(() => (failures-- > 0 ? Effect.fail(new Error('timed out')) : Effect.succeed(pair))),
    getConnectionsAmong: () => Effect.succeed((options.held ?? []).map((artifact_id) => ({ artifact_id }))),
  } as unknown as ModelService
  const session = useArrangementSession(() => Effect.succeed([]))
  session.open(geometry)
  if (options.commands) session.step({ ...session.state.value!, commands: options.commands })
  const editing = { session } as unknown as DiagramEditing
  const members = computed(() => [
    { alias: 'W', id: WHOLE, name: 'Whole', type: 'application-component' },
    { alias: 'P', id: PART, name: 'Part', type: 'application-component' },
  ])
  return effectScope().run(() => useDropFeedback(svc, editing, ref(null), () => context, members))!
}

describe('a drop on an element that may hold the dropped one', () => {
  it('asks whether to make it a part where no containment relation joins them yet', async () => {
    expect(await feedback().settled('P', 'W')).toEqual({ kind: 'nest', words: 'Nest in Whole…' })
  })

  it('is no refusal when the ontology could not be read, and asks again on the next drop', async () => {
    const told = feedback({ failures: 1 })
    expect(await told.settled('P', 'W')).toBeNull()
    expect(await told.settled('P', 'W')).toEqual({ kind: 'nest', words: 'Nest in Whole…' })
  })
})

describe('a drop on the element that already holds it', () => {
  it('is its part, by the relation the model holds: nothing is asked', async () => {
    expect(await feedback({ held: [COMPOSITION] }).settled('P', 'W')).toEqual({
      kind: 'part', words: 'Into Whole', holding: { relation: COMPOSITION, drawn: false },
    })
  })

  it('is its part, by the relation this session creates', async () => {
    const created: CanvasCommand = {
      op: 'model.relation.create', artifact_id: COMPOSITION, description: '', src_multiplicity: '', tgt_multiplicity: '',
    }
    expect(await feedback({ commands: [created] }).settled('P', 'W')).toEqual({
      kind: 'part', words: 'Into Whole', holding: { relation: COMPOSITION, drawn: true },
    })
  })

  it('is not held by a relation of a kind that does not contain', async () => {
    const serving = `${WHOLE}---${PART}@@archimate-serving`
    expect(await feedback({ held: [serving] }).settled('P', 'W')).toEqual({ kind: 'nest', words: 'Nest in Whole…' })
  })
})
