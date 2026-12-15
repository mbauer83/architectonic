<script setup lang="ts">
/**
 * A reading's flow on a graph canvas: one path per edge the reading reaches, laid over the edge's line.
 *
 * Declarative, where a rendered diagram is painted by hand (`diagramReadingPaint`): the canvas's edges
 * are Vue's, so the flow is a path Vue renders along the same course, in the product's one flow style
 * (`styles/readingFlow.css`). An edge is drawn from its source to its target, so the dots travel the
 * model direction without asking which end is which.
 *
 * Flows move in step: the whole set is keyed as one, so a flow that joins restarts every animation from
 * the same instant rather than running a fraction of a period behind the ones already moving.
 */
import { computed } from 'vue'
import type { GraphEdge } from '../composables/useForceGraph'
import type { EdgeFlow } from './GraphCanvas.helpers'

const props = defineProps<{
  edges: readonly GraphEdge[]
  flowOf: (edge: GraphEdge) => EdgeFlow | null
  pathOf: (edge: GraphEdge) => string
}>()

const flows = computed(() => props.edges.flatMap((edge, index) => {
  const kind = props.flowOf(edge)
  return kind ? [{ edge, index, kind }] : []
}))
const startedTogether = computed(() => flows.value.map((flow) => flow.index).join(','))
</script>

<template>
  <g
    v-if="flows.length > 0"
    :key="startedTogether"
    class="graph-flows"
  >
    <path
      v-for="flow in flows"
      :key="flow.index"
      class="reading-flow graph-flow"
      :class="{ 'reading-flow--pulse': flow.kind === 'pulse' }"
      :data-source="flow.edge.source"
      :data-target="flow.edge.target"
      :d="pathOf(flow.edge)"
    />
  </g>
</template>

<style scoped>
/* In the graph's own units, as its edges are: the dots scale with the picture. */
.graph-flow { vector-effect: none; }
</style>
