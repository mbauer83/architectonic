import { computed, type Ref } from 'vue'
import type { Reach, ReadingRelation } from '../../domain/diagramReading'
import type { EdgeFlow } from '../components/GraphCanvas.helpers'
import type { GraphEdge } from './useForceGraph'
import { useReading } from './useReading'

/**
 * A graph explorer's reading: the flow along what the selected node reaches over the drawn edges.
 *
 * The reading is the diagram reader's own (`useReading`): the same walk, the same reach, the same
 * latching toggle remembered under the same key. What differs is the picture. A graph canvas draws
 * its edges itself, so the flow is handed to it as a callback (`GraphCanvas`'s `edgeFlow`) rather than
 * painted, and nothing steps back: on a graph a selection is a by-product of walking — the root is
 * selected on arrival and every expansion selects — so dimming what it does not reach would fade most
 * of the picture after each step. The flow alone marks the reach.
 *
 * Generic over the surface: whether a relation has a direction is its vocabulary's to say.
 */
export function useGraphFlow(options: {
  selectedId: Readonly<Ref<string | null>>
  /** The edges the canvas draws: the reach walks what is on the picture, not what is loaded. */
  edges: Readonly<Ref<readonly GraphEdge[]>>
  /** Whether an edge's relation has a direction to travel; without one its flow is a pulse. */
  directedOf: (edge: GraphEdge) => boolean
}) {
  const { selectedId, edges, directedOf } = options
  const focus = computed(() => (selectedId.value ? [selectedId.value] : []))
  // An edge carries no id of its own; its place among the drawn edges names it for the walk.
  const relations = computed((): ReadingRelation[] => edges.value.map((edge, index) => ({
    id: String(index), source: edge.source, target: edge.target, directed: directedOf(edge),
  })))
  const reading = useReading({ focus, relations })

  const flowing = computed((): ReadonlyMap<GraphEdge, EdgeFlow> | null => {
    const flow = reading.flow.value
    return flow && new Map(edges.value.flatMap((edge, index): [GraphEdge, EdgeFlow][] => {
      const relation = flow.get(String(index))
      return relation ? [[edge, relation.directed ? 'travel' : 'pulse']] : []
    }))
  })

  return {
    /** What the canvas asks per edge. */
    edgeFlow: (edge: GraphEdge): EdgeFlow | null => flowing.value?.get(edge) ?? null,
    /** Everything `GraphFlowControls` takes; null while nothing is selected, when there is nothing to read, and
     * where no flow is offered (under reduced motion), since the flow is all a graph shows of a reach. */
    controls: computed(() => (reading.reading.value && reading.flowOffered.value
      ? { reach: reading.reach.value, flowOn: reading.flowOn.value }
      : null)),
    setReach: (reach: Reach): void => { reading.reach.value = reach },
    toggleFlow: reading.toggleFlow,
  }
}
