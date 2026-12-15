/**
 * The relation dialog (03·8) offers first the relations the model holds from one element to the other
 * that this diagram does not draw — kept, one is drawn, a diagram change — then the types the ontology
 * permits that the model does not hold — kept, one is created, a model change.
 */
import { describe, expect, it, vi } from 'vitest'
import { computed, ref } from 'vue'
import { Effect } from 'effect'
import type { ModelService } from '../../../application/ModelService'
import type { DiagramContext } from '../../../domain'
import { stableConnectionId } from '../../../domain/artifactId'
import { useCanvasRelation } from '../useCanvasRelation'
import type { DiagramEditing } from '../useDiagramEditing'

const A = 'FNC@1.a.record'
const B = 'BOB@2.b.repository'
const held = (type: string) => ({ artifact_id: `${A}---${B}@@${type}`, source: A, target: B, conn_type: type })

type Derived = { connection_type: string; storable: boolean; routes: string[] }

const dialog = (
  drawnOnDiagram: readonly string[], nested: readonly string[] = [], derived: readonly Derived[] = [],
) => {
  const svc = {
    getOntologyPair: () => Effect.succeed({
      connection_types: ['archimate-access', 'archimate-association', ...derived.map((one) => one.connection_type)],
      symmetric: [], relationship_kind_map: {},
      derivation: { direct: ['archimate-access', 'archimate-association'], derived },
    }),
    getConnectionsAmong: () => Effect.succeed([held('archimate-access'), held('archimate-serving')]),
  } as unknown as ModelService
  const editing = { session: { state: ref({ commands: [] }), geometry: ref(null) } } as unknown as DiagramEditing
  const context = {
    connections: drawnOnDiagram.map((artifact_id) => ({ artifact_id })),
    diagram: { connection_ids_used: [...drawnOnDiagram, ...nested] },
  } as unknown as DiagramContext
  const members = computed(() => [{ alias: 'a', id: A, type: 'function' }, { alias: 'b', id: B, type: 'business-object' }])
  const [apply, draw] = [vi.fn(), vi.fn()]
  const relation = useCanvasRelation(
    svc, editing, () => context, members, { source: ref('a'), target: ref('') }, () => {}, () => {}, apply, draw,
  )
  return { relation, apply, draw }
}

describe('the relation dialog between two drawn elements', () => {
  it('offers the model relations the diagram does not draw, then the types the model does not hold', async () => {
    const { relation } = dialog([held('archimate-serving').artifact_id])
    await relation.pair('b')
    expect(relation.inModel.value.map((one) => one.type)).toEqual(['archimate-access'])
    expect(relation.options.value.map((one) => one.type)).toEqual(['archimate-association'])
    expect(relation.drawing.value).toBe(held('archimate-access').artifact_id)
  })

  it('does not offer a relation the diagram draws by nesting one element in the other', async () => {
    const { relation } = dialog([held('archimate-serving').artifact_id], [held('archimate-access').artifact_id])
    await relation.pair('b')
    expect(relation.inModel.value).toEqual([])
  })

  it('says which of the types to create the ontology derives, and from what', async () => {
    const { relation } = dialog([], [], [{
      connection_type: 'archimate-flow', storable: true, routes: ['function archimate-serving business-object'],
    }])
    await relation.pair('b')
    expect(relation.options.value).toEqual([
      { type: 'archimate-association', derived: false, follows: '' },
      { type: 'archimate-flow', derived: true, follows: 'function serving business-object' },
    ])
  })

  it('draws a model relation chosen, and creates a type chosen instead', async () => {
    const { relation, apply, draw } = dialog([])
    await relation.pair('b')
    relation.label.value = 'reads'
    relation.keep()
    expect(draw).toHaveBeenCalledWith(held('archimate-access').artifact_id, expect.objectContaining({ label: 'reads' }))
    relation.drawing.value = ''
    relation.kind.value = 'archimate-association'
    relation.keep()
    expect(apply).toHaveBeenCalledWith(
      expect.objectContaining({ op: 'model.relation.create', artifact_id: `${A}---${B}@@archimate-association` }),
      expect.anything(),
    )
  })
})

describe('a drawn line read back for editing', () => {
  it('is the relation the edit session says the line draws, read by the one lookup it keeps', () => {
    const record = {
      artifact_id: held('archimate-access').artifact_id, conn_type: 'archimate-access', edge_key: 'K',
      source_name: 'Record', target_name: 'Repository', content_text: '',
    }
    const relationAt = vi.fn((index: number) => (index === 0 ? record : null))
    const editing = {
      session: { state: ref({ commands: [] }), geometry: ref({ relations: [{ index: 0, key: 'K', source: 'a', target: 'b' }] }) },
      relationAt,
    } as unknown as DiagramEditing
    const context = { connections: [], diagram: { connection_ids_used: [] } } as unknown as DiagramContext
    const members = computed(() => [{ alias: 'a', id: A, type: 'function' }, { alias: 'b', id: B, type: 'business-object' }])
    const relation = useCanvasRelation(
      {} as ModelService, editing, () => context, members, { source: ref(''), target: ref('') },
      () => {}, () => {}, vi.fn(), vi.fn(),
    )

    expect(relation.labelOf(0)?.id).toBe(record.artifact_id)
    expect(relationAt).toHaveBeenCalledWith(0)
    expect(relation.labelOf(1)).toBeNull()
  })
})

describe('a drawn relation kept after editing its label', () => {
  const id = held('archimate-access').artifact_id
  const edited = (stated: Record<string, unknown> | null) => {
    const record = {
      artifact_id: id, conn_type: 'archimate-access', source_name: 'Record', target_name: 'Repository',
      content_text: 'A long description of why the record is read from the repository.',
    }
    const editing = {
      session: { state: ref({ commands: [] }), geometry: ref({ relations: [{ index: 0, key: stableConnectionId(id), source: 'a', target: 'b' }] }) },
      relationAt: (index: number) => (index === 0 ? record : null),
    } as unknown as DiagramEditing
    const context = {
      connections: [], diagram: { connection_ids_used: [id], extra: { connections: stated ? [stated] : [] } },
    } as unknown as DiagramContext
    const members = computed(() => [{ alias: 'a', id: A, type: 'function' }, { alias: 'b', id: B, type: 'business-object' }])
    const apply = vi.fn()
    const relation = useCanvasRelation(
      {} as ModelService, editing, () => context, members, { source: ref(''), target: ref('') },
      () => {}, () => {}, apply, vi.fn(),
    )
    relation.editLine(0)
    relation.label.value = 'reads'
    relation.keep()
    return apply.mock.calls[0]?.[1] as Record<string, unknown>
  }

  it('draws the label it was given, not the relation\'s description as well', () => {
    expect(edited({ artifact_id: id })).toEqual(expect.objectContaining({ label: 'reads', include_description: false }))
    expect(edited(null)).toEqual(expect.objectContaining({ label: 'reads', include_description: false }))
  })

  it('keeps a description the diagram already draws on that line', () => {
    expect(edited({ artifact_id: id, include_description: true }))
      .toEqual(expect.objectContaining({ label: 'reads', include_description: true }))
  })
})

describe('a relation created on the canvas', () => {
  it('does not draw its description on the line', async () => {
    const { relation, apply } = dialog([])
    await relation.pair('b')
    relation.drawing.value = ''
    relation.kind.value = 'archimate-association'
    relation.description.value = 'Why they are associated.'
    relation.keep()
    expect(apply).toHaveBeenCalledWith(expect.anything(), expect.objectContaining({ include_description: false }))
  })
})
