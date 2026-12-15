import { diagramDetailRoute } from '../router/artifactRoutes'
import { computed, nextTick, ref, shallowRef, watch, type Ref } from 'vue'
import type { Router } from 'vue-router'
import type { ModelService } from '../../application/ModelService'
import type { DiagramConnection, EntityDetail, DiagramContextEntity } from '../../domain'
import { useQuery } from './useQuery'
import { useSelectionEdits } from './useSelectionEdits'
import type { RepoError } from '../../ports/ModelRepository'
import type { NotFoundError } from '../../domain'
import type { MarkdownError } from '../../application/MarkdownService'
import type { DrilldownTarget } from '../views/DiagramDetailView.helpers'
import {
  lookupViewerExtension, neutralizeSentinelLink, readingLinesOf, resolveElementMap, selectionLinesOf,
} from '../lib/diagramViewerExtensions'
import { type Lines, listenToLines, selectableLines } from '../lib/connectionLines'
import { clearOnBackgroundClick } from '../lib/diagramBackgroundClick'

/** The only two `DiagramContext['diagram']` fields this composable actually reads — a real
 * persisted diagram's full detail record satisfies this structurally, but so does an
 * ephemeral, never-persisted rendering (a viewpoint's ad-hoc `diagram` execution) that has
 * no artifact id/version/status of its own to report. */
export interface DiagramSvgSelectionDetail {
  diagram_type: string
  diagram_entities?: unknown
}

/**
 * Wires click-to-select interactivity into a rendered diagram SVG (entities, connections,
 * diagram-type-specific sub-parts, C4 drill-down badges) and owns the resulting selection
 * state (which entity/connection/sub-part is selected, the inline edge-label editor).
 * Re-attaches whenever the SVG or the entity/connection lists it needs to match against
 * change. Delegates all type-specific node matching to the diagram type's viewer extension
 * (`resolveElementMap`) — this composable only knows about the generic click/select contract.
 */
export function useDiagramSvgSelection(options: {
  svc: ModelService
  router: Router
  svgHtml: Ref<string | null>
  detail: Ref<DiagramSvgSelectionDetail | null>
  diagramEntities: Ref<readonly DiagramContextEntity[]>
  diagramConnections: Ref<readonly DiagramConnection[]>
  drilldownByEntityId: Ref<Record<string, DrilldownTarget[]>>
  diagramId: Ref<string>
  /** The window the picture is moved inside. A click on its bare surface, beside the picture, deselects too. */
  viewport: Ref<HTMLElement | null>
  reload: () => void
}) {
  const {
    svc, router, svgHtml, detail, diagramEntities, diagramConnections, drilldownByEntityId, diagramId, viewport, reload,
  } = options

  const viewerExtension = ref(lookupViewerExtension(detail.value?.diagram_type))
  watch(detail, (d) => { viewerExtension.value = lookupViewerExtension(d?.diagram_type) })

  const svgContainer = ref<HTMLElement | null>(null)
  const svgNodeElems = ref(new Map<string, Element[]>())
  const svgEdgeElems = ref(new Map<string, Element[]>())
  const svgWalked = ref(new Map<string, Element[]>())
  const svgInk = ref<Element[]>([])
  // The lines a press selects a relation by, in this mapping: what the keyboard reaches after the elements.
  const relationLines = shallowRef<Lines<DiagramConnection>>(new Map())
  const prevHighlighted = ref<Element[]>([])
  let hoveredElems: Element[] = []
  const selectedConnectionGroup = ref<SVGGElement | null>(null)
  let interactivityController: AbortController | null = null
  let attachRun = 0

  // Several entities may be selected at once (Shift adds or takes one away): the diagram reader reads
  // what they reach together. `selectedId` is the one entity whose details the sidebar shows, and so is
  // null unless exactly one is selected; setting it selects that one alone.
  const selectedIds = ref<readonly string[]>([])
  const selectedId = computed<string | null>({
    get: () => (selectedIds.value.length === 1 ? selectedIds.value[0] : null),
    set: (id) => { selectedIds.value = id === null ? [] : [id] },
  })
  const selectedConnection = ref<DiagramConnection | null>(null)
  //: Which drill-down targets a reader is being asked to choose between, and where the badge they
  //: clicked sits on screen. Null while nothing is being asked.
  const drilldownChoice = ref<{ targets: DrilldownTarget[]; nodeName: string; x: number; y: number } | null>(null)

  const chooseDrilldown = (target: DrilldownTarget) => {
    drilldownChoice.value = null
    void router.push(diagramDetailRoute(target.diagramId))
  }
  // Opaque payload from the diagram type's viewer extension; rendered by its detailComponent.
  const selectedSubPart = ref<unknown>(null)
  // Bumped whenever the selected entity or sub-part changes, so the sidebar can re-mount its
  // detail editors on a new selection — a fresh selection always opens in read-only view, never
  // stuck in the previous element's edit form.
  const selectionToken = ref(0)
  let selectedSubPartEls: Element[] = []
  const entityQuery = useQuery<EntityDetail, RepoError | NotFoundError | MarkdownError>()

  // The raw diagram-entities record for the selected entity (by stable id), across every
  // diagram-only type array. This is the AUTHORITATIVE source of a classifier's own fields
  // (role/provenance/note/tags) — unlike the synthesized `EntityRecord.extra`, which the indexer
  // builds from non-list fields only and so omits list fields such as `tags`.
  const selectedEntityRecord = computed<Record<string, unknown> | null>(() => {
    const id = selectedId.value
    const de = detail.value?.diagram_entities
    if (!id || typeof de !== 'object' || de === null) return null
    for (const value of Object.values(de as Record<string, unknown>)) {
      if (!Array.isArray(value)) continue
      const match = value.find(
        (r): r is Record<string, unknown> =>
          typeof r === 'object' && r !== null && (r as Record<string, unknown>).id === id,
      )
      if (match) return match
    }
    return null
  })

  const edits = useSelectionEdits({ svc, diagramId, selectedConnection, reload })

  watch([selectedId, selectedSubPart], () => { selectionToken.value += 1 })

  /** Mark what the selection is drawn as, and nothing else: asked on every selection and every mapping. */
  const markSelected = () => {
    for (const el of prevHighlighted.value) el.classList.remove('svg-selected')
    prevHighlighted.value = selectedIds.value.flatMap((id) => svgNodeElems.value.get(id) ?? [])
    for (const el of prevHighlighted.value) el.classList.add('svg-selected')
  }
  watch(selectedIds, markSelected)

  /**
   * Hover highlights the whole mapped group, exactly as selection does — not the one element
   * the pointer happens to be over. An artifact rarely maps to a single element: PlantUML emits
   * one `<a>` per text run, so a wrapped step label arrives as several anchors, and an activity
   * step also maps its own shape. A CSS `:hover` can only ever light up the run under the
   * pointer, which read as the label breaking apart on hover.
   */
  const setHovered = (artifactId: string | null) => {
    for (const el of hoveredElems) el.classList.remove('svg-hovered')
    hoveredElems = artifactId ? svgNodeElems.value.get(artifactId) ?? [] : []
    for (const el of hoveredElems) el.classList.add('svg-hovered')
  }

  const clearConnection = () => {
    selectedConnectionGroup.value?.classList.remove('svg-conn-selected')
    selectedConnectionGroup.value = null
    selectedConnection.value = null
  }
  const clearSubPart = () => {
    for (const el of selectedSubPartEls) el.classList.remove('svg-subpart-selected')
    selectedSubPartEls = []
    selectedSubPart.value = null
  }
  const selectConnection = (conn: DiagramConnection, el: SVGGElement) => {
    if (selectedId.value) selectedId.value = null
    clearSubPart()
    const same = selectedConnection.value?.artifact_id === conn.artifact_id
    clearConnection()
    if (!same) {
      selectedConnection.value = conn
      selectedConnectionGroup.value = el
      el.classList.add('svg-conn-selected')
    }
  }
  const selectSubPart = (subPartDetail: unknown, elements: Element[] = []) => {
    clearConnection()
    if (selectedId.value) { selectedId.value = null; entityQuery.reset() }
    clearSubPart()
    selectedSubPart.value = subPartDetail
    selectedSubPartEls = elements
    for (const el of elements) el.classList.add('svg-subpart-selected')
  }
  /** *additive* (Shift): add the entity to the selection, or take it out if it is in. */
  const selectEntity = (id: string, additive = false) => {
    clearConnection()
    clearSubPart()
    if (additive && selectedIds.value.length > 0) {
      const has = selectedIds.value.includes(id)
      selectedIds.value = has ? selectedIds.value.filter((one) => one !== id) : [...selectedIds.value, id]
      if (selectedId.value) entityQuery.run(svc.getEntity(selectedId.value))
      else entityQuery.reset()
      return
    }
    // Selecting what is already selected is a no-op, not a deselect. Clicking a shape twice is
    // something a reader does while reading it — to bring the panel back into focus, or because the
    // first click landed on a label rather than the body — and taking the panel away in answer to
    // that is a surprise. Deselection is `clearSelection`, reached by clicking away from everything.
    if (selectedId.value === id) return
    selectedIds.value = [id]
    entityQuery.run(svc.getEntity(id))
  }

  /** Nothing selected at all — the answer to a click that landed on no selectable thing. */
  const clearSelection = () => {
    clearConnection()
    clearSubPart()
    if (selectedIds.value.length > 0) {
      selectedIds.value = []
      entityQuery.reset()
    }
  }

  /**
   * An edit saved from the sidebar changed what the selected entity says. The diagram is reloaded
   * for its labels, and the entity is read again, because the panel shows the entity read rather than
   * the diagram: reloading only the diagram left the panel showing the values from before the save.
   */
  const entityEdited = () => {
    reload()
    if (selectedId.value) entityQuery.run(svc.getEntity(selectedId.value))
  }

  // Delegate selectable node sub-parts (e.g. datatype attribute rows) to the diagram type's
  // viewer extension, if any — keeps all type-specific knowledge out of this generic view.
  const attachNodeSubParts = (g: SVGGElement, entityId: string, signal: AbortSignal) => {
    const ext = viewerExtension.value
    const diagramTypeEntities = detail.value?.diagram_entities
    if (!ext || typeof diagramTypeEntities !== 'object' || diagramTypeEntities === null) return
    ext.attachNodeSubParts({
      entityId,
      node: g,
      diagramEntities: diagramTypeEntities as Record<string, unknown>,
      signal,
      onSelect: selectSubPart,
    })
  }

  const attachInteractivity = async () => {
    const runId = ++attachRun
    await nextTick()
    await new Promise<void>((resolve) => requestAnimationFrame(() => resolve()))
    if (runId !== attachRun) return
    // What the last mapping gave the picture is taken away only here, with the next one in hand. Taken away
    // before the wait, a picture that stayed on screen was heard by nothing for a frame — longer on a busy
    // machine — and a click in that time selected nothing.
    interactivityController?.abort()
    interactivityController = new AbortController()
    const { signal } = interactivityController
    setHovered(null)
    svgNodeElems.value = new Map()
    svgEdgeElems.value = new Map()
    svgWalked.value = new Map()
    svgInk.value = []
    relationLines.value = new Map()
    const svgEl = svgContainer.value?.querySelector('svg')
    if (!svgEl || !diagramEntities.value.length) { markSelected(); return }

    clearOnBackgroundClick(viewport.value ?? svgEl, svgContainer, clearSelection, signal)

    // Renderer-specific SVG↔artifact matching lives behind the viewer-extension contract; this
    // composable only consumes the resulting maps, never the diagram type's SVG conventions
    // directly.
    const rawDiagramEntities = detail.value?.diagram_entities
    const { nodes, edges, walked, ink, lines } = resolveElementMap(detail.value?.diagram_type, svgEl, {
      entities: diagramEntities.value,
      connections: diagramConnections.value,
      diagramEntities: typeof rawDiagramEntities === 'object' && rawDiagramEntities !== null
        ? (rawDiagramEntities as Record<string, unknown>)
        : undefined,
    })

    svgNodeElems.value = nodes
    // The selection outlives the picture it was made on: a picture drawn again shows it again.
    markSelected()
    for (const [artifactId, elems] of nodes) {
      for (const g of elems) {
        // Mapped representatives may be group/anchor elements OR bare shapes (an activity
        // step's rect/polygon, mapped so the whole step is clickable, not only its label).
        if (!(g instanceof SVGElement)) continue
        g.setAttribute('data-entity-id', artifactId)
        g.addEventListener('click', (ev) => {
          ev.stopPropagation(); ev.preventDefault(); selectEntity(artifactId, ev.shiftKey)
        }, { signal })
        g.addEventListener('mouseenter', () => setHovered(artifactId), { signal })
        g.addEventListener('mouseleave', () => setHovered(null), { signal })
        if (g instanceof SVGGElement) attachNodeSubParts(g, artifactId, signal)
        else if (g instanceof SVGAElement) neutralizeSentinelLink(g)
      }
    }

    // Inject drill-down badges for entities that scope a child C4 diagram.
    // Badges sit at the node's top-right corner inside the SVG coordinate space (first occurrence).
    // On a picture mapped before, the badges of that mapping are still drawn.
    for (const drawn of Array.from(svgEl.querySelectorAll('.c4-drill-badge'))) drawn.remove()
    const drillTargets = drilldownByEntityId.value
    for (const [artifactId, targets] of Object.entries(drillTargets)) {
      if (!targets.length) continue
      const entityEl = svgNodeElems.value.get(artifactId)?.[0]
      if (!(entityEl instanceof SVGGraphicsElement)) continue
      try {
        const bbox = entityEl.getBBox()
        if (!bbox.width || !bbox.height) continue
        const badgeG = document.createElementNS('http://www.w3.org/2000/svg', 'g')
        badgeG.setAttribute('class', 'c4-drill-badge')
        badgeG.setAttribute('transform', `translate(${bbox.x + bbox.width - 18},${bbox.y + 2})`)
        const br = document.createElementNS('http://www.w3.org/2000/svg', 'rect')
        br.setAttribute('width', '16'); br.setAttribute('height', '14'); br.setAttribute('rx', '3')
        br.setAttribute('fill', '#1e40af'); br.setAttribute('opacity', '0.85')
        br.setAttribute('cursor', 'pointer')
        badgeG.appendChild(br)
        const bt = document.createElementNS('http://www.w3.org/2000/svg', 'text')
        bt.setAttribute('x', '8'); bt.setAttribute('y', '11')
        bt.setAttribute('text-anchor', 'middle'); bt.setAttribute('font-size', '10')
        bt.setAttribute('fill', 'white'); bt.setAttribute('pointer-events', 'none')
        bt.textContent = '⤵'
        badgeG.appendChild(bt)
        svgEl.appendChild(badgeG)
        badgeG.addEventListener('click', (ev) => {
          ev.stopPropagation()
          // One target navigates; several ask. A container drawn one concern at a time has no
          // "main" component view to prefer, so the reader picks — the same affordance the
          // download control uses when a diagram offers more than one format.
          if (targets.length === 1) {
            void router.push(diagramDetailRoute(targets[0].diagramId))
            return
          }
          const nodeName = diagramEntities.value.find((e) => e.artifact_id === artifactId)?.name ?? ''
          drilldownChoice.value = { targets, nodeName, x: ev.clientX, y: ev.clientY }
        }, { signal })
      } catch { /* getBBox unavailable in non-rendered contexts */ }
    }

    // A line is one relation's, the first that claims it — in this mapping: the picture may be one mapped
    // before, whose lines carry the id an earlier mapping gave them and are no longer listened to.
    const pressable = selectableLines(selectionLinesOf({ edges, lines }), diagramConnections.value)
    listenToLines(pressable, selectConnection, signal)
    relationLines.value = pressable
    svgEdgeElems.value = edges
    svgWalked.value = walked ?? new Map()
    svgInk.value = ink ?? []
  }

  // The picture is mapped as an element, so a new element is mapped whatever it holds: the same picture
  // mounted again — after the edit canvas, after a placeholder — is the same text and nothing mapped.
  watch(
    [svgHtml, diagramEntities, diagramConnections, svgContainer],
    () => { void attachInteractivity() }, { flush: 'post' },
  )

  /**
   * Whether the reader has anything selected at all — an entity, a connection, or a sub-part.
   *
   * Derived here rather than at each view, because the three refs it reads are this composable's
   * state and a view spelling the disjunction itself would go stale the day a fourth kind of
   * selection is added: it would keep answering "nothing selected" while something was.
   */
  const hasSelection = computed(
    () => selectedIds.value.length > 0 || selectedConnection.value !== null || selectedSubPart.value !== null,
  )

  return {
    drilldownChoice,
    chooseDrilldown,
    viewerExtension,
    svgContainer,
    selectedId,
    selectedIds,
    /** What each selectable entity is drawn as, once the picture is mapped. */
    nodeElements: svgNodeElems,
    /** The lines of every relation a reading walks: the connections' and those it walks in their place. */
    readingLines: computed(() => readingLinesOf({ edges: svgEdgeElems.value, walked: svgWalked.value })),
    /** What the picture draws that is no relation's: faded by every reading. */
    inkElements: svgInk,
    setHovered,
    /** The lines a press selects a relation by, each with its relation, once the picture is mapped. */
    relationLines,
    /** Select the relation *group* draws, or nothing where it is the one selected, as a press on the line does. */
    selectConnection,
    /** The line the selected relation was selected at; null while none is. */
    selectedLine: computed(() => selectedConnectionGroup.value),
    selectedConnection,
    selectedSubPart,
    hasSelection,
    selectedEntityRecord,
    selectionToken,
    entityQuery,
    edgeLabelInput: edits.edgeLabelInput,
    edgeLabelMutation: edits.edgeLabelMutation,
    selectEntity,
    clearConnection,
    clearSubPart,
    clearSelection,
    entityEdited,
    saveEdgeLabel: edits.saveEdgeLabel,
    metadataMutation: edits.metadataMutation,
    patchEntityMetadata: edits.patchEntityMetadata,
  }
}
