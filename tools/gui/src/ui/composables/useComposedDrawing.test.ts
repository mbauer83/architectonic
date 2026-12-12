/**
 * A candidate read on a view generated from its scope draws what it creates: the generated view has no stored
 * diagram behind it, so it is composed over the candidate's own picture, which starts from that view.
 */
import { Effect } from 'effect'
import { describe, expect, it } from 'vitest'
import { shallowRef } from 'vue'
import type { Extent } from '../../domain/layout/geometry'
import { SHAPE_DRAWING } from '../../domain/layout/__tests__/canvasDrawingFixtures'
import type { CandidateComparison } from '../../domain/schemas/candidates'
import type { LayoutGeometry } from '../../domain/schemas/diagramLayoutGeometry'
import { type ComposedDrawingAccess, useComposedDrawing } from './useComposedDrawing'

const STORE = 'APP@1786967678.R_K3YAQ'
const CACHE = 'APP@1795700000.IdxCach.index-read-cache'
const CANDIDATE = 'CAND@1795685981.VJ9xSMc.cached-index-store'

const at = (left: number, top: number, right: number, bottom: number): Extent => ({ left, top, right, bottom })
const element = (alias: string, key: string) => ({
  alias, key, label: alias, extent: at(20, 40, 120, 80), inside: undefined, words: [], outside_label: undefined,
  drawing: SHAPE_DRAWING,
})
const picture = (...elements: ReturnType<typeof element>[]): LayoutGeometry => ({
  artifact_id: '', name: 'Cached index store', canvas: at(0, 0, 600, 400), backdrop: [],
  surround: { drawn: at(0, 0, 0, 0), parts: [] }, elements, boxes: [], relations: [],
})
const GENERATED = picture(element('S', STORE))

/** The candidate that creates Index Read Cache and renames the store, read on the view generated from its scope. */
const comparison = (drawing: LayoutGeometry | undefined): CandidateComparison => ({
  candidate: CANDIDATE, base: 'model', stack: [CANDIDATE], standing: [],
  diff: [{ kind: 'entity', target: '$ref:1795700000-IdxCach', change: 'added', fields: {} }],
  view: {
    entities: [
      {
        id: '$ref:1795700000-IdxCach', artifact_id: CACHE,
        fields: { artifact_type: 'application-component', name: 'Index Read Cache', group: 'platform-core' },
      },
      { id: STORE, fields: { artifact_type: 'application-component', name: 'Artifact Index Backing Store' } },
    ],
    connections: [],
  },
  ...(drawing ? { drawing } : {}),
})

const START = {
  diagram: {
    artifact_id: '', name: 'Cached index store', diagram_type: 'archimate-layered',
    entity_ids_used: [STORE], connection_ids_used: [],
  },
  entities: [{ artifact_id: STORE, name: 'Artifact Index Store' }],
  connections: [],
  candidate_connections: [],
}

/** A server that serves the candidate's own picture, and refuses every stored-diagram read. */
const fakeServer = () => {
  const previews: { id: string; composition: unknown }[] = []
  const svc = {
    getDiagramContext: () => Effect.die('a generated view has no stored diagram'),
    previewLayoutGeometry: () => Effect.die('a generated view has no stored diagram'),
    readCandidatePictureContext: () => Effect.succeed(START),
    previewCandidatePicture: (id: string, composition: unknown) => {
      previews.push({ id, composition })
      return Effect.succeed(picture(element('S', STORE), element('C', CACHE)))
    },
  } as unknown as ComposedDrawingAccess
  return { svc, previews }
}

const settled = () => new Promise((resolve) => setTimeout(resolve, 30))

describe('useComposedDrawing', () => {
  it('draws what a candidate creates over the view generated from its scope', async () => {
    const server = fakeServer()
    const read = comparison(GENERATED)
    const { drawing } = useComposedDrawing(server.svc, () => read)
    await settled()
    expect(server.previews.map((one) => one.id)).toEqual([CANDIDATE])
    expect(JSON.stringify(server.previews[0]?.composition)).toContain(CACHE)
    expect(drawing.value?.elements.map((one) => one.key)).toEqual([STORE, CACHE])
  })

  it('draws what a candidate creates where it reads over nothing the model holds yet', async () => {
    const server = fakeServer()
    const read = comparison(undefined)
    const { drawing } = useComposedDrawing(server.svc, () => read)
    await settled()
    expect(server.previews.map((one) => one.id)).toEqual([CANDIDATE])
    expect(drawing.value?.elements.map((one) => one.key)).toContain(CACHE)
  })

  it('keeps the boxes of the generated view when the candidate relates two elements one of them holds', async () => {
    const box = (alias: string, label: string, rule: Record<string, string>, inside?: string) => ({
      alias, kind: inside ? 'type' as const : 'domain' as const, section: 'boxes' as const, label, rule,
      extent: at(0, 0, 300, 300), words: [], drawing: SHAPE_DRAWING, ...(inside ? { inside } : {}),
    })
    // The view draws the two components in an Application Components box inside the Application layer; a
    // relation between them is what the renderer, boxing by itself, would draw them bare for.
    const boxed: LayoutGeometry = {
      ...picture(element('S', STORE), element('C', CACHE)),
      boxes: [
        box('D', 'Application', { domain: 'application' }),
        box('T', 'Application Components', { type: 'application-component' }, 'D'),
      ],
    }
    const server = fakeServer()
    const read: CandidateComparison = {
      ...comparison(boxed), diff: [],
      view: {
        entities: [{ id: STORE, fields: { name: 'Artifact Index Store' } }, { id: CACHE, fields: { name: 'Cache' } }],
        connections: [{ source_entity: CACHE, connection_type: 'archimate-serving', target_entity: STORE, fields: {} }],
      },
    }
    const svc = {
      ...server.svc,
      readCandidatePictureContext: () => Effect.succeed({
        ...START, diagram: { ...START.diagram, entity_ids_used: [STORE, CACHE] },
        entities: [{ artifact_id: STORE, name: 'Artifact Index Store' }, { artifact_id: CACHE, name: 'Cache' }],
      }),
    } as unknown as ComposedDrawingAccess
    useComposedDrawing(svc, () => read)
    await settled()

    const composition = server.previews[0]?.composition as {
      authored_groupings?: unknown; proposed_relations: { artifact_id: string }[]
    }
    expect(composition.proposed_relations.map((one) => one.artifact_id)).toEqual([`${CACHE}---${STORE}@@archimate-serving`])
    expect(composition.authored_groupings).toEqual([{
      label: 'Application', 'entity-ids': [], rule: { domain: 'application' },
      groups: [{ label: 'Application Components', 'entity-ids': [], rule: { type: 'application-component' } }],
    }])
  })

  it('draws the composed picture with the rendering options its start states', async () => {
    // A generated view states its type boxes (`type_boxes: automatic`); the picture composed over it is drawn the
    // same way, or the view's own type box would go the moment the candidate adds something to it.
    const server = fakeServer()
    const svc = {
      ...server.svc,
      readCandidatePictureContext: () => Effect.succeed({
        ...START, diagram: { ...START.diagram, rendering_options: { type_boxes: 'automatic' } },
      }),
    } as unknown as ComposedDrawingAccess
    useComposedDrawing(svc, () => comparison(GENERATED))
    await settled()

    const composition = server.previews[0]?.composition as { rendering_options?: Record<string, string> }
    expect(composition.rendering_options).toEqual({ type_boxes: 'automatic' })
  })

  it('composes a candidate read on a stored diagram through its own picture read on that diagram', async () => {
    // Regression: it previewed through the stored diagram's own preview, which stands for a save into the
    // diagram and refuses one drawn by hand — so a read on such a diagram drew nothing the candidate creates.
    const DIAGRAM = 'ADG@1795700000.Stored1.index-store'
    const contexts: (string | undefined)[] = []
    const previews: (string | undefined)[] = []
    const svc = {
      getDiagramContext: () => Effect.die('a candidate is not read through the diagram it is drawn on'),
      previewLayoutGeometry: () => Effect.die('a candidate is never previewed as a save into a diagram'),
      readCandidatePictureContext: (id: string, on?: string) => {
        contexts.push(on)
        return Effect.succeed({ ...START, diagram: { ...START.diagram, artifact_id: on ?? id } })
      },
      previewCandidatePicture: (_id: string, _composition: unknown, on?: string) => {
        previews.push(on)
        return Effect.succeed(picture(element('S', STORE), element('C', CACHE)))
      },
    } as unknown as ComposedDrawingAccess
    const stored = { ...GENERATED, artifact_id: DIAGRAM }
    const read = shallowRef(comparison(stored))
    const { drawing } = useComposedDrawing(svc, () => read.value)
    await settled()

    expect(contexts).toEqual([DIAGRAM])
    expect(previews).toEqual([DIAGRAM])
    expect(drawing.value?.elements.map((one) => one.key)).toEqual([STORE, CACHE])
  })

  it('says it is composing while the served picture stands in for one that renames, creates and relates', async () => {
    // The served picture draws the store under its old name and nothing the candidate creates: until the
    // composed picture arrives it is not the candidate, and a reader (or a capture) must be told so.
    const server = fakeServer()
    let arrive: (drawn: LayoutGeometry) => void = () => undefined
    const slow = {
      ...server.svc,
      previewCandidatePicture: () => Effect.promise(() => new Promise<LayoutGeometry>((resolve) => { arrive = resolve })),
    } as unknown as ComposedDrawingAccess
    const read: CandidateComparison = {
      ...comparison(GENERATED),
      view: {
        ...comparison(GENERATED).view,
        connections: [{ source_entity: CACHE, connection_type: 'archimate-serving', target_entity: STORE, fields: {} }],
      },
    }
    const { drawing, composing } = useComposedDrawing(slow, () => read)
    await settled()
    expect(drawing.value).toBe(GENERATED)
    expect(composing.value).toBe(true)

    arrive(picture(element('S', STORE), element('C', CACHE)))
    await settled()
    expect(composing.value).toBe(false)
    expect(drawing.value?.elements.map((one) => one.key)).toEqual([STORE, CACHE])
  })

  it('is not composing once a candidate that changes nothing drawn is read', async () => {
    const server = fakeServer()
    const read: CandidateComparison = { ...comparison(GENERATED), view: { entities: [], connections: [] } }
    const { drawing, composing } = useComposedDrawing(server.svc, () => read)
    await settled()
    expect(composing.value).toBe(false)
    expect(drawing.value).toBe(GENERATED)
  })

  it('leaves the served picture standing where the preview is refused', async () => {
    const server = fakeServer()
    const refusing = {
      ...server.svc, previewCandidatePicture: () => Effect.fail({ _tag: 'RepoError', message: 'no' }),
    } as unknown as ComposedDrawingAccess
    const read = comparison(GENERATED)
    const { drawing } = useComposedDrawing(refusing, () => read)
    await settled()
    expect(drawing.value).toBe(GENERATED)
  })
})
