<script setup lang="ts">
import { inject, onMounted, watch, computed, ref, toRef } from 'vue'
import { useRoute } from 'vue-router'
import { modelServiceKey } from '../keys'
import { useGraphSelection } from '../composables/useGraphSelection'
import type { GraphNode, GraphEdge } from '../composables/useForceGraph'
import { useGraphFacets } from '../composables/useGraphFacets'
import GraphCanvas from '../components/GraphCanvas.vue'
import FullscreenDock from '../components/FullscreenDock.vue'
import GraphExploreHeader from '../components/GraphExploreHeader.vue'
import GraphExplorePanels from '../components/GraphExplorePanels.vue'
import GraphExploreSidebar from '../components/GraphExploreSidebar.vue'
import GraphExploreToolbar from '../components/GraphExploreToolbar.vue'
import {
  nodeVisualFor, edgeStyleKey, distanceColor, effectiveExplorationFill, DOMAIN_COLORS,
} from './GraphExploreView.helpers'
import { useExplorationLayout } from '../composables/useExplorationLayout'
import { useFreeExploration } from '../composables/useFreeExploration'
import { useGraphViewpointExploration } from '../composables/useGraphViewpointExploration'
import { useGraphSnapshot } from '../composables/useGraphSnapshot'
import { FREE_LAYOUT_MODES } from '../composables/useFreeExplorationLayout'
import { useGraphExploreViewport } from '../composables/useGraphExploreViewport'
import { useAggregatedExploration } from '../composables/useAggregatedExploration'
import type { AdHocExecution } from '../lib/adHocExecution'
import { useNeighbourRelations } from '../composables/useNeighbourRelations'
import { useGraphEdgeVisual } from '../composables/useGraphEdgeVisual'
import { useGraphFlow } from '../composables/useGraphFlow'
import { useRelationDirections } from '../composables/useRelationDirections'

const props = defineProps<{ adHoc?: AdHocExecution }>()

const svc = inject(modelServiceKey)!
const route = useRoute()
// Absent on the unanchored exploration route, which shows a viewpoint's whole population.
const rootId = computed(() => (route.params.artifactId as string | undefined) ?? '')

// One node, one edge or nothing; clearing it is what flies the sidebar back out in fullscreen.
const {
  selectedId, selectedEdge, selectedDetail, detail: sd,
  selectNode, selectEdge: onEdgeClick, clearGraphSelection,
} = useGraphSelection(svc)

const canvasRef = ref<InstanceType<typeof GraphCanvas> | null>(null)
const {
  graph, onCanvasResized, onDragTick, fitToView, spacing, applyPreset, relayoutForMode, switchLayout,
} = useGraphExploreViewport({
  rootId, canvasRef,
  drawnEdges: (): readonly GraphEdge[] => facets.visible.value.edges,
  hasViewpoint: (): boolean => selectedViewpointSlug.value !== null,
})
const {
  nodes, edges, layoutMode, addNode, addEdge, markExpanded, collapseNode, spreadAroundParent,
  settleForceLayout, applyGroupClusterLayout, applyRadialLayout,
} = graph

// `facets.visible` is what the canvas draws: a filter hides from the picture, never from the model.
const keepWhateverIsFiltered = computed(() => (rootId.value ? [rootId.value] : []))

// Free exploration: no viewpoint population on screen, so the reader's walk decides what is drawn.
const isFreeExploration = computed(() => selectedViewpointSlug.value === null && !props.adHoc)
const neighbourRelations = useNeighbourRelations({ nodes, edges, rootId, offered: isFreeExploration })

const facets = useGraphFacets<GraphNode, GraphEdge>({
  svc, nodes, edges: neighbourRelations.drawn, alwaysKeep: keepWhateverIsFiltered,
})

// The flow along what the selected node reaches, over the edges the picture draws (B172).
const flow = useGraphFlow({
  selectedId, edges: computed(() => facets.visible.value.edges), directedOf: useRelationDirections(svc),
})

/** Nothing drawn and nothing selected — what every incoming population starts from. */
const clearGraph = () => {
  nodes.value = []
  edges.value = []
  clearGraphSelection()
}

const { snapshotError, takeSnapshot } = useGraphSnapshot(
  () => (canvasRef.value ? { svgEl: canvasRef.value.svgEl, frame: canvasRef.value.frame } : null),
  () => sd.value?.name ?? rootId.value,
)

// ── Viewpoint-driven exploration ────────────────────────────────────────────
// The catalog, the execution and everything read off a result. The graph itself stays here:
// what a population does to the picture is this view's business, so it is passed in.

const {
  viewpoints, selectedViewpointSlug, viewpointExecution, viewpointPrompt,
  selectedPresentation, entityStyleById, connectionStyleIndex, connectionSummaryIndex,
  diagnostics, selectedEnvelope, legend, scaleGradients,
  loadViewpointCatalog, runAdHocExploration, restoreFromAddress, onSelectViewpoint, rerunViewpoint,
} = useGraphViewpointExploration(svc, toRef(props, 'adHoc'), {
  clearGraph,
  populate: () => { resetExpansion(); populateFromResult() },
  loadRoot: () => { void loadRoot() },
})

const selectedEdgeSummary = computed(() => {
  const edge = selectedEdge.value
  if (!edge) return null
  return connectionSummaryIndex.value.get(edgeStyleKey(edge.source, edge.target, edge.connType)) ?? null
})

// ── Anchored executions: hop distances, distance fill, anchor marking ───────

const {
  anchorIds, isAnchor, hopDepthById, maxHopDepth, hasUnrankedNodes,
  layoutOverride, applyExplorationLayout, setExplorationLayout,
} = useExplorationLayout(viewpointExecution.result, selectedPresentation, {
  applyRadialLayout, settleForceLayout, applyGroupClusterLayout, fitToView,
})

// ── Scale-adaptive aggregation (over-budget populations open as super-nodes) ──
const {
  activeAggregation, aggregationHint, missingMemberCount,
  populateFromResult, toggleAggregate, resetExpansion, isAggregateNodeId,
} = useAggregatedExploration(viewpointExecution.result, {
  clear: () => { nodes.value = []; edges.value = [] },
  addNode,
  addEdge,
  finalize: () => {
    for (const n of nodes.value) void resolveNodeDomain(n)
    applyExplorationLayout()
  },
})

/** The fill for nodes the projection leaves uncolored — by domain unless the presentation
 * asks for hop distance. A projection-provided `node_color` still wins in `nodeVisualFor`. */
const explorationFill = computed(() =>
  effectiveExplorationFill(selectedPresentation.value?.displayOptions['color_by'], maxHopDepth.value),
)
const nodeFallbackFill = (n: GraphNode) => {
  const depth = hopDepthById.value.get(n.id)
  return explorationFill.value === 'hop-distance' && depth !== undefined
    ? distanceColor(depth, maxHopDepth.value)
    : DOMAIN_COLORS[n.domain ?? ''] ?? '#6b7280'
}
const nodeVisual = (n: GraphNode) =>
  nodeVisualFor(entityStyleById.value.get(n.id)?.style, nodeFallbackFill(n), n.artifactType)
const edgeVisual = useGraphEdgeVisual(connectionStyleIndex, connectionSummaryIndex)

// ── Data loading ─────────────────────────────────────────────────────────────

const { resolveNodeDomain, expandNode, loadRoot, errorMessage: explorationError } = useFreeExploration({
  svc, nodes, edges, rootId, active: isFreeExploration,
  addNode, addEdge, markExpanded, spreadAroundParent,
  relayout: relayoutForMode, isAggregateNodeId,
  selectNode,
})

onMounted(() => {
  if (props.adHoc) {
    void loadViewpointCatalog().then(() => runAdHocExploration())
    return
  }
  void loadViewpointCatalog().then(() => restoreFromAddress())
  void loadRoot()
})
watch(rootId, () => { if (selectedViewpointSlug.value === null) void loadRoot() })

/**
 * Re-apply the arrangement, from whichever half of this surface owns it.
 *
 * A viewpoint execution is arranged by its presentation — `group_by` names the dimension and the
 * layered domain ordering follows from it — while free exploration is arranged by the toolbar,
 * grouping by the domain each node carries. Sending a viewpoint's population through the
 * free-exploration layout asks nodes for a `domain` they are still resolving, so every one answers
 * `unknown` and the layers the presentation had just banded collapse into one grid.
 */
const relayoutCurrentSurface = () => {
  if (selectedViewpointSlug.value !== null) applyExplorationLayout()
  else relayoutForMode()
}

// Rearrange when the filter changes the population or changes the springs in force mode.
watch(
  [() => facets.visible.value.nodes.length, () => facets.visible.value.edges.length],
  ([nodesNow, edgesNow], [nodesBefore, edgesBefore]) => {
    if (nodesNow > 0 && (nodesNow !== nodesBefore || (layoutMode.value === 'force' && edgesNow !== edgesBefore))) {
      relayoutCurrentSurface()
    }
  },
)

const graphErrors = computed(() => [
  ...(isFreeExploration.value && explorationError.value ? [explorationError.value] : []),
  ...(snapshotError.value ? [`The snapshot could not be taken: ${snapshotError.value}`] : []),
])

// ── Selection ────────────────────────────────────────────────────────────────

const onNodeClick = (n: GraphNode) => {
  if (isAggregateNodeId(n.id)) {
    toggleAggregate(n.id)
    return
  }
  selectNode(n.id)
}

const onNodeDblClick = (n: GraphNode) => {
  // A viewpoint's result is a fixed population — no incremental expand/collapse.
  if (selectedViewpointSlug.value !== null) return
  if (n.expanded) {
    collapseNode(n.id, rootId.value)
    relayoutForMode(n.id)
  } else {
    void expandNode(n.id)
  }
}

/**
 * Which nodes carry the anchor ring.
 *
 * A viewpoint execution names its own anchors. Free exploration has exactly one — the entity
 * the route opened on — and it used to be marked no differently from anything else, so a few
 * expansions in there was nothing on screen saying where the walk had started. The ring is the
 * same one anchored viewpoint presentations use, deliberately: one meaning, one marking.
 */
const isAnchorNode = (id: string) =>
  isAnchor(id) || (isFreeExploration.value && id === rootId.value)

const shownEdgeCount = (nodeId: string) =>
  edges.value.filter((e) => e.source === nodeId || e.target === nodeId).length

// + badge: unexpanded AND connections not yet shown (never in viewpoint mode: a
// viewpoint's population is fixed, no incremental expand).
const showExpandBadge = (n: GraphNode) =>
  selectedViewpointSlug.value === null && !n.expanded
  && (n.totalConns === undefined || n.totalConns > shownEdgeCount(n.id))
</script>

<template>
  <div class="graph-layout">
    <div class="graph-canvas">
      <GraphExploreHeader
        :root-id="rootId"
        :viewpoint-slug="adHoc ? null : selectedViewpointSlug"
      >
        <!-- In the header row normally; over the canvas once it owns the screen. Docked by the
             same component the sidebar uses, so the two move by one mechanism. -->
        <GraphExploreToolbar
          :fullscreen-host="canvasRef?.frameEl ?? null"
          :is-fullscreen="canvasRef?.isFullscreen ?? false"
          :show-viewpoint-picker="!adHoc"
          :selected-viewpoint-slug="selectedViewpointSlug"
          :viewpoints="viewpoints"
          :filter="facets.panelProps.value"
          :neighbour-relations="neighbourRelations.toggle.value"
          :layout="{
            viewpointActive: selectedViewpointSlug !== null,
            layoutMode,
            layoutModes: FREE_LAYOUT_MODES,
            layoutOverride,
            activeSpacing: spacing.label,
            radialAvailable: anchorIds.length > 0,
          }"
          @select-viewpoint="onSelectViewpoint"
          @show-neighbour-relations="neighbourRelations.show"
          @toggle-facet="facets.toggle"
          @reset-facets="facets.reset"
          @snapshot="takeSnapshot"
          @switch-layout="switchLayout"
          @set-exploration-layout="setExplorationLayout"
          @apply-preset="applyPreset"
        />
      </GraphExploreHeader>
      <GraphExplorePanels
        :viewpoint-active="selectedViewpointSlug !== null"
        :execution="viewpointExecution"
        :envelope="selectedEnvelope"
        :prompt="viewpointPrompt"
        :diagnostics="diagnostics"
        :legend="legend"
        :scale-gradients="scaleGradients"
        :aggregation="{ current: activeAggregation, hint: aggregationHint, missingMemberCount }"
        :depths="explorationFill === 'hop-distance' ? [...hopDepthById.values()] : null"
        :has-unranked="hasUnrankedNodes"
        :domains="nodes.map((n) => n.domain)"
        @rerun="rerunViewpoint"
      />
      <p
        v-for="message in graphErrors"
        :key="message"
        class="graph-error"
        role="status"
      >
        {{ message }}
      </p>
      <GraphCanvas
        ref="canvasRef"
        :nodes="facets.visible.value.nodes"
        :edges="facets.visible.value.edges"
        :selected-id="selectedId"
        :selected-edge="selectedEdge"
        :node-visual="nodeVisual"
        :edge-visual="edgeVisual"
        :edge-flow="flow.edgeFlow"
        :is-anchor="isAnchorNode"
        :show-expand-badge="showExpandBadge"
        :cluster-edges="layoutMode === 'cluster'"
        @node-click="onNodeClick"
        @node-dblclick="onNodeDblClick"
        @edge-click="onEdgeClick"
        @drag-tick="onDragTick"
        @resized="onCanvasResized"
        @background-click="clearGraphSelection"
      />
    </div>

    <!-- Beside the canvas normally; teleported inside it once it owns the screen, because the
         browser paints nothing outside a fullscreen element and a docked panel would simply
         vanish. Revealed on selection there, since a permanent panel over a full-screen graph
         covers the thing being read most of the time. Same component, same rule, as a diagram. -->
    <FullscreenDock
      :fullscreen-host="canvasRef?.frameEl ?? null"
      :is-fullscreen="canvasRef?.isFullscreen ?? false"
      :revealed="selectedId !== null || selectedEdge !== null"
    >
      <GraphExploreSidebar
        :selected-id="selectedId"
        :selected-edge="selectedEdge"
        :selected-edge-summary="selectedEdgeSummary"
        :detail="sd ?? null"
        :loading="selectedDetail.loading.value"
        :error-message="selectedDetail.errorMessage.value"
        :flow="flow.controls.value"
        @update:reach="flow.setReach"
        @toggle-flow="flow.toggleFlow"
      />
    </FullscreenDock>
  </div>
</template>

<style scoped>
.graph-layout { display: flex; height: calc(100vh - 96px); gap: 0; margin: -24px; }

/* min-width: 0 — a flex item defaults to min-width: auto, so the canvas column was sized by
   its header's intrinsic width rather than by the space left over. The header grows as the
   viewpoint controls fill in, which widened the canvas mid-load and pushed the fixed-width
   sidebar past the right edge of the viewport. */
.graph-canvas {
  flex: 1; min-width: 0; display: flex; flex-direction: column;
  background: var(--paper); position: relative;
}

.graph-error {
  margin: 0; padding: 8px 16px; font-size: 13px; color: var(--danger-strong); background: var(--danger-soft);
}
</style>
