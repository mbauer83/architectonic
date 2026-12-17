import { copyText } from '../lib/clipboard'
import { computed, ref, watch, type Ref } from 'vue'
import type { RouteLocationNormalizedLoaded, Router } from 'vue-router'
import type { ModelService } from '../../application/ModelService'
import type { DiagramContext } from '../../domain'
import type { ReachedRow } from '../../domain/diagramReadingLists'
import type { ReadingOffer } from '../../domain/schemas/diagram-types'
import type { ShowToast } from '../keys'
import type { useDiagramSvgSelection } from './useDiagramSvgSelection'
import type { useFittedPanZoom } from './useFittedPanZoom'
import { useDiagramReader } from './useDiagramReader'
import { useReadingAddress } from './useReadingAddress'
import { useReadingKeyboard } from './useReadingKeyboard'
import { drawnExtentOf } from '../lib/svgExtent'
import { readingSubject } from '../lib/readingWords'
import { drawnMarksOf, extentOfMarks, type OverviewMark } from '../lib/diagramOverview'
import { DRAFT_STATUS } from '../../domain/layout/canvasComposition'
import { entityTypeLabel } from '../../domain/entityTypeLabel'

/** The class an element a Reading panel row points at carries on the picture. */
const POINTED = 'reading-pointed'

/**
 * The diagram reader as the diagram page mounts it: the reading (`useDiagramReader`), its address
 * (`useReadingAddress`) and its keyboard (`useReadingKeyboard`), joined to the page's selection and
 * window, and the Reading panel's rows. One call, so the page holds the wiring in one line rather than
 * the three composables' plumbing.
 */
export function useDiagramPageReader(options: {
  svc: Pick<ModelService, 'getDiagramTypeConnectionTypes' | 'getDerivedNeighbors'>
  route: RouteLocationNormalizedLoaded
  router: Router
  context: Ref<DiagramContext | null>
  /** View mode with the picture drawn: the only time there is a reading. */
  viewing: Ref<boolean>
  selection: ReturnType<typeof useDiagramSvgSelection>
  panZoom: ReturnType<typeof useFittedPanZoom>
  host: Ref<HTMLElement | null>
  toast: ShowToast
  /** What reading a diagram of this type offers, as its type declares it: null for none, undefined until known. */
  offer: Readonly<Ref<ReadingOffer | null | undefined>>
}) {
  const { context, selection, panZoom, offer } = options
  const reader = useDiagramReader({ svc: options.svc, context, viewing: options.viewing, selection, offer })
  const entityById = computed(() =>
    new Map((context.value?.entities ?? []).map((entity) => [entity.artifact_id, entity])))
  const select = (ids: readonly string[]) => {
    if (ids.length === 0) { selection.clearSelection(); return }
    selection.selectEntity(ids[0])
    for (const id of ids.slice(1)) selection.selectEntity(id, true)
  }

  const drawnAt = (id: string) => drawnExtentOf(selection.nodeElements.value.get(id) ?? [])

  /** Find an element (owner, Q21): select it and glide the window to it at a size it reads at. */
  const find = (id: string) => {
    selection.selectEntity(id)
    const extent = drawnAt(id)
    if (extent) panZoom.goTo(extent)
  }

  /** Where the reading is, for the overview to mark and for its names to be written over a small picture. */
  const marks = computed((): OverviewMark[] => {
    const focus = new Set(reader.focus.value)
    const ids = [...focus, ...reader.reached.value.incoming, ...reader.reached.value.outgoing]
    return [...new Set(ids)].flatMap((id) => {
      const extent = drawnAt(id)
      return extent ? [{ id, extent, selected: focus.has(id), name: entityById.value.get(id)?.name ?? id }] : []
    })
  })
  /** Every element the picture draws, named, for its names to be written over a small picture (04·1). */
  const boxes = computed((): OverviewMark[] => (options.viewing.value
    ? drawnMarksOf(selection.nodeElements.value, (id) => entityById.value.get(id)?.name) : []))
  /** `F`: the window fitted to the selected relation's line, or to the reading, the elements the overview marks. */
  const frame = () => {
    const line = selection.selectedLine.value
    const extent = line ? drawnExtentOf([line]) : extentOfMarks(marks.value)
    if (extent) panZoom.frame(extent)
  }
  const address = useReadingAddress({
    route: options.route, router: options.router,
    ready: computed(() => options.viewing.value && selection.nodeElements.value.size > 0),
    selectedIds: selection.selectedIds, drawnIds: () => [...entityById.value.keys()], reach: reader.reach, select,
    window: {
      moved: panZoom.isTransformed, current: panZoom.windowView, show: panZoom.showView, reset: panZoom.resetView,
      changes: () => [panZoom.scale.value, panZoom.tx.value, panZoom.ty.value],
    },
  })
  const keyboard = useReadingKeyboard({
    host: options.host, nodeElements: selection.nodeElements, relationLines: selection.relationLines,
    hasSelection: selection.hasSelection,
    selectLine: ({ relation, group }) => selection.selectConnection(relation, group),
    describe: (id) => {
      const entity = entityById.value.get(id)
      return entity
        ? { name: entity.name, type: entityTypeLabel(entity.artifact_type), draft: entity.status === DRAFT_STATUS }
        : null
    },
    select: (id, additive) => selection.selectEntity(id, additive),
    clear: selection.clearSelection, frame, frameBox: panZoom.frame, reveal: panZoom.reveal, enabled: options.viewing,
  })

  const rowOf = (id: string): ReachedRow[] => {
    const entity = entityById.value.get(id)
    return entity ? [{ id, name: entity.name, type: entity.artifact_type, domain: entity.domain }] : []
  }
  const panel = computed(() => {
    const focus = reader.focus.value
    return {
      title: readingSubject(focus.map((id) => entityById.value.get(id)?.name ?? id)),
      reach: reader.reach.value, flowOn: reader.flowOn.value,
      follows: offer.value?.reach ?? '', flowOffered: reader.flowOffered.value,
      drawn: {
        incoming: reader.reached.value.incoming.flatMap(rowOf), outgoing: reader.reached.value.outgoing.flatMap(rowOf),
      },
      notDrawn: reader.notDrawn.value, derived: reader.derived.value,
    }
  })

  /** The elements a panel row points at, outlined on the picture apart from the selection's own blue. */
  const pointed = ref<readonly string[]>([])
  watch([pointed, selection.nodeElements], ([ids, nodes], [before]) => {
    for (const id of before ?? []) for (const node of nodes.get(id) ?? []) node.classList.remove(POINTED)
    for (const id of ids) for (const node of nodes.get(id) ?? []) node.classList.add(POINTED)
  })

  const copyLink = async () => {
    try {
      await copyText(address.link())
      options.toast('Link to this reading copied: selection, reach and window.')
    } catch {
      options.toast('The link could not be copied; the address bar holds it.', 'error')
    }
  }

  /** The canvas is one `Tab` stop in view mode, named for what it holds and how to go in. */
  const hostAttributes = computed(() => (options.viewing.value
    ? {
      tabindex: 0,
      'aria-label': `Diagram ${context.value?.diagram.name ?? ''}: Enter or an arrow key reaches its elements`,
    }
    : {}))

  return {
    reading: reader.reading, offer, panel, hostAttributes, onKeydown: keyboard.onKeydown, find, marks, boxes,
    /** The flow on every relation while nothing is selected: whether its switch is offered, whether it is
     * switched on, and the switch. Not offered under reduced motion. */
    wholeFlow: {
      offered: reader.wholeFlowOffered, on: reader.wholeFlowOn, toggle: reader.toggleWholeFlow,
      /** How the canvas stops it while it is shown; null while it is not. */
      chip: computed(() => (reader.whole.value ? { stop: reader.toggleWholeFlow } : null)),
    },
    /** What the Reading panel asks for, by its event names. */
    panelEvents: {
      'update:reach': (reach: typeof reader.reach.value) => { reader.reach.value = reach },
      'toggle-flow': reader.toggleFlow,
      frame,
      'copy-link': copyLink,
      clear: () => selection.clearSelection(),
      select: (id: string) => select([id]),
      hover: (id: string | null) => selection.setHovered(id),
      point: (ids: readonly string[]) => { pointed.value = ids },
    },
  }
}
