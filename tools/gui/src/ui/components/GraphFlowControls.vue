<script setup lang="ts">
/**
 * A graph explorer's reading controls: the flow toggle, and while the flow is on, how far it follows
 * the relations from the selected node.
 *
 * The two controls are the diagram reader's own. The reach is offered only with the flow because the
 * flow is all a graph shows of a reach (`useGraphFlow`): a control whose setting changes nothing on
 * screen is not offered.
 */
import type { Reach } from '../../domain/diagramReading'
import ReadingFlowToggle from './ReadingFlowToggle.vue'
import ReadingReachControl from './ReadingReachControl.vue'

defineProps<{ reach: Reach; flowOn: boolean; reducedMotion: boolean }>()
defineEmits<{ 'update:reach': [reach: Reach]; 'toggle-flow': [] }>()
</script>

<template>
  <section
    class="graph-reading"
    aria-label="Reading"
    data-testid="graph-reading"
  >
    <ReadingFlowToggle
      :flow-on="flowOn"
      :reduced-motion="reducedMotion"
      @toggle-flow="$emit('toggle-flow')"
    />
    <ReadingReachControl
      v-if="flowOn"
      :reach="reach"
      @update:reach="$emit('update:reach', $event)"
    />
  </section>
</template>

<style scoped>
/* The controls' rows carry the sidebar card's own inset; the section sits flush in whichever sidebar holds it. */
.graph-reading { margin: 0 0 12px; padding: 2px 0; border: 1px solid var(--hair); border-radius: 6px; }
</style>
