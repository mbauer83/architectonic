import { nextTick, ref, watch, type Ref } from 'vue'
import { SPACING_PRESETS, type SpacingPreset } from './graphSpacingPresets'
import { useForceGraph, type GraphEdge, type GraphNode } from './useForceGraph'
import { useFreeExplorationLayout } from './useFreeExplorationLayout'

interface ExplorationCanvas {
  readonly dragging: GraphNode | null
  fitToView: () => void
  refitUnlessUserFramed: () => void
}

/** Graph geometry, free-exploration layouts, and when each movement reframes the canvas. */
export function useGraphExploreViewport({ rootId, canvasRef, drawnEdges, hasViewpoint }: {
  rootId: Ref<string>
  canvasRef: Readonly<Ref<ExplorationCanvas | null>>
  drawnEdges: () => readonly GraphEdge[]
  hasViewpoint: () => boolean
}) {
  const svgWidth = ref(800)
  const svgHeight = ref(600)
  const onCanvasResized = (width: number, height: number) => {
    svgWidth.value = width
    svgHeight.value = height
  }
  const graph = useForceGraph(() => svgWidth.value, () => svgHeight.value, 'radial', drawnEdges)
  const {
    nodes, options, layoutMode, settleForceLayout, applyGroupClusterLayout, applyRadialLayout, animateForceLayout,
  } = graph

  /** Bring the force layout to rest and frame it — the pair every structural change needs. */
  const settleAndFit = () => { settleForceLayout(); fitToView() }

  const onDragTick = () => {
    if (layoutMode.value !== 'force') return
    // Nothing runs while the pointer is down: the dragged node already follows it, and letting
    // the simulation run means every *other* node drifts under the user's hand. One synchronous
    // settle on release, so the graph is at rest — and hit-testable — the moment it is let go.
    if (canvasRef.value?.dragging) return
    settleAndFit()
  }
  const fitToView = () => {
    // Deferred by one tick on purpose. Callers fit immediately after replacing `nodes`, but
    // the canvas reads them as a prop, so within the same tick it still sees the previous
    // array — and for the common case of "populate, then fit" that array is empty. Fitting an
    // empty set yields the identity box, which looks like the fit simply never happened: the
    // graph sits wherever the layout put it, at whatever scale the container had on mount.
    void nextTick(() => { canvasRef.value?.fitToView() })
  }

  /**
   * Keep the graph framed *while* it moves, unless the user has framed it themselves.
   *
   * The per-frame callback for animated layouts. It cannot be a plain `fitToView`: that runs on
   * every frame of a three-second animation and overwrites the viewBox each time, so a wheel
   * zoom during the motion was undone on the very next frame and the control read as dead. The
   * user's framing wins from the moment they touch it — which is the contract
   * `refitUnlessUserFramed` already states for container resizes.
   */
  const keepFramed = () => {
    void nextTick(() => { canvasRef.value?.refitUnlessUserFramed() })
  }

  /** The spacing rung in force, so every layout can read its own units from one choice. */
  const spacing = ref<SpacingPreset>(SPACING_PRESETS[1])

  const applyPreset = (p: SpacingPreset) => {
    spacing.value = p
    options.repulsion = p.repulsion
    options.idealDist = p.idealDist
    relayoutForMode()
  }

  const { applyDomainClusterLayout, relayout: relayoutForMode, switchLayout } = useFreeExplorationLayout({
    nodes, rootId, layoutMode,
    ringSpacing: () => spacing.value.ringSpacing,
    labelArc: () => spacing.value.labelArc,
    cellGap: () => spacing.value.cellGap,
    applyGroupClusterLayout, applyRadialLayout, animateForceLayout, fitToView, keepFramed,
  })

  /**
   * Re-lay the clusters whenever the population changes, whatever changed it.
   *
   * Expansions overlap: double-clicking a second node while the first is still fetching adds
   * nodes *after* that first expansion computed its layout, and a layout is a snapshot — the
   * late arrivals were never in it, so they stayed wherever the initial scatter dropped them,
   * on top of whatever was already there. Making the layout self-correcting is what closes
   * that off, rather than trying to serialise every path that can add a node.
   *
   * Cannot recurse: laying out moves nodes, it never adds or removes them.
   */
  watch(() => nodes.value.length, () => {
    if (layoutMode.value !== 'cluster' || hasViewpoint()) return
    void nextTick(() => applyDomainClusterLayout())
  })

  return {
    graph, onCanvasResized, onDragTick, fitToView, spacing, applyPreset, relayoutForMode, switchLayout,
  }
}
