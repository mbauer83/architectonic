import { computed, ref, watch, type Ref } from 'vue'
import { Effect, Exit } from 'effect'
import type { ModelService } from '../../application/ModelService'
import type { DiagramContext } from '../../domain'
import type { DerivedNeighbor } from '../../domain/schemas/entities'
import type { ReadingRelation } from '../../domain/diagramReading'
import type { ReadingOffer } from '../../domain/schemas/diagram-types'
import { derivedOf, notDrawnOf } from '../../domain/diagramReadingLists'
import { paintReading, type FlowOf } from '../lib/diagramReadingPaint'
import { pictureReadingOf } from '../lib/pictureReadings'
import { useReading } from './useReading'

/** What the reader needs of the picture's selection: the selected entities and what everything is drawn as. */
export interface ReaderSelection {
  readonly selectedIds: Ref<readonly string[]>
  readonly nodeElements: Ref<ReadonlyMap<string, readonly Element[]>>
  /** The lines of every relation a reading walks (`readingLinesOf`). */
  readonly readingLines: Readonly<Ref<ReadonlyMap<string, readonly Element[]>>>
  readonly inkElements: Ref<readonly Element[]>
  readonly svgContainer: Ref<HTMLElement | null>
}

/**
 * The diagram reader (B97) on a diagram page in view mode: select, and the rest steps back.
 *
 * The selection is the picture's own (`useDiagramSvgSelection`); the reading of it — what it reaches
 * along the drawn relations, the reach and the flow toggle — is `useReading`, which the graph explorers
 * share. This is the page-bound part: which relation types have a direction, the marks on the rendered
 * picture (`paintReading`), and the lists of what the picture leaves out: the model's relations for the
 * selection that are not drawn, and the relationships the model derives through other elements.
 *
 * Only in view mode. In edit mode a selection means "this is what I am arranging", and nothing dims.
 */
export function useDiagramReader(options: {
  svc: Pick<ModelService, 'getDiagramTypeConnectionTypes' | 'getDerivedNeighbors'>
  context: Ref<DiagramContext | null>
  /** Whether the page is in view mode with its picture drawn. */
  viewing: Ref<boolean>
  selection: ReaderSelection
  /** What reading a diagram of this type offers, as its type declares it: null for none, undefined until known. */
  offer: Readonly<Ref<ReadingOffer | null | undefined>>
}) {
  const { svc, context, viewing, selection, offer } = options
  // Nothing is read where the type offers no reading, and nothing until it has said what it offers.
  const focus = computed(() => (viewing.value && offer.value ? selection.selectedIds.value : []))

  // The diagram type's connection catalogue says which types have no direction (`symmetric`).
  const undirected = ref<ReadonlySet<string>>(new Set())
  watch(() => context.value?.diagram.diagram_type, async (diagramType) => {
    if (!diagramType) return
    const exit = await Effect.runPromiseExit(svc.getDiagramTypeConnectionTypes(diagramType))
    if (Exit.isFailure(exit)) return
    undirected.value = new Set(exit.value.flatMap((item) =>
      (item.symmetric === true && typeof item.connection_type === 'string' ? [item.connection_type] : [])))
  }, { immediate: true })

  // What a reach walks is the type's to say: the relations stated, the kinds its offer follows, or its own reading.
  const read = computed(() => pictureReadingOf(context.value?.diagram.diagram_type, {
    entities: context.value?.entities ?? [], connections: context.value?.connections ?? [],
    diagramEntities: context.value?.diagram.diagram_entities ?? undefined, undirected: undirected.value,
  }, offer.value))
  const relations = computed((): readonly ReadingRelation[] => read.value.relations)
  const {
    reach, reading, reached, flow, whole, flowOn, flowOffered, wholeFlowOn, wholeFlowOffered, toggleFlow,
    toggleWholeFlow,
  } =
    useReading({
      focus, relations, ends: computed(() => read.value.ends), flowOffered: computed(() => offer.value?.flow === true),
      wholeOffered: computed(() => viewing.value && Boolean(offer.value)),
    })

  const notDrawn = computed(() => notDrawnOf({
    selection: focus.value,
    candidates: context.value?.candidate_connections ?? [],
    // A relation drawn as one element nested in another is drawn, though not as an arrow among the connections.
    drawnRelations: new Set([
      ...(context.value?.connections ?? []).map((connection) => connection.artifact_id),
      ...context.value?.diagram.connection_ids_used ?? [],
    ]),
    drawnEntities: new Set((context.value?.entities ?? []).map((entity) => entity.artifact_id)),
    undirected: undirected.value,
    reach: reach.value,
  }))

  // Derived relationships, read once per selected element and kept while the page shows the diagram.
  const derivedById = ref(new Map<string, readonly DerivedNeighbor[] | 'loading' | 'failed'>())
  watch(focus, (ids) => {
    for (const id of ids) {
      if (derivedById.value.has(id)) continue
      derivedById.value.set(id, 'loading')
      void Effect.runPromiseExit(svc.getDerivedNeighbors(id)).then((exit) => {
        derivedById.value.set(id, Exit.isSuccess(exit) ? exit.value : 'failed')
      })
    }
  })
  watch(() => context.value?.diagram.artifact_id, () => { derivedById.value = new Map() })
  const derived = computed(() => {
    const states = focus.value.map((id) => derivedById.value.get(id))
    const loaded = new Map(focus.value.flatMap((id, index) => {
      const state = states[index]
      return Array.isArray(state) ? [[id, state]] : []
    }))
    return {
      ...derivedOf(loaded, reach.value, undirected.value),
      loading: states.some((state) => state === 'loading' || state === undefined),
      failed: states.some((state) => state === 'failed'),
    }
  })

  watch([reached, reading, flow, selection.nodeElements, selection.readingLines, selection.inkElements], () => {
    const svg = selection.svgContainer.value?.querySelector('svg')
    if (!svg) return
    if (!reading.value && !whole.value) {
      paintReading(svg, selection.nodeElements.value, selection.readingLines.value, null)
      return
    }
    const flowOf = flow.value && new Map([...flow.value].map(([id, relation]): [string, FlowOf] =>
      [id, { directed: relation.directed, target: selection.nodeElements.value.get(relation.target) ?? [] }]))
    // The whole diagram's flow dims nothing: every element and every relation drawn is part of it.
    const paint = whole.value
      ? { lit: new Set(selection.nodeElements.value.keys()), relations: new Set(selection.readingLines.value.keys()),
          flow: flowOf }
      : { lit: new Set([...focus.value, ...reached.value.incoming, ...reached.value.outgoing]),
          relations: reached.value.relations, flow: flowOf }
    paintReading(svg, selection.nodeElements.value, selection.readingLines.value, paint, selection.inkElements.value)
  }, { flush: 'post' })

  return {
    reach, reading, focus, reached, notDrawn, derived, flowOn, flowOffered, toggleFlow,
    whole, wholeFlowOn, wholeFlowOffered, toggleWholeFlow,
  }
}
