<script setup lang="ts">
/**
 * The assurance graph explorer's detail panel: the selected node or edge, whichever is current, and
 * for a node the reading controls above its detail. The counterpart of `GraphExploreSidebar`; it
 * reads a selection and renders it, and mutates nothing.
 */
import type { Reach } from '../../domain/diagramReading'
import type { GraphEdge } from '../composables/useForceGraph'
import AssuranceNodeDetail from './AssuranceNodeDetail.vue'
import GraphFlowControls from './GraphFlowControls.vue'

defineProps<{
  selectedNodeId: string | null
  selectedEdge: GraphEdge | null
  /** The reading of the selected node, where one is selected. See `useGraphFlow`. */
  flow: InstanceType<typeof GraphFlowControls>['$props'] | null
}>()
defineEmits<{ 'update:reach': [reach: Reach]; 'toggle-flow': [] }>()
</script>

<template>
  <aside class="graph-sidebar">
    <h2 class="sidebar-title">
      Details
    </h2>
    <div
      v-if="selectedEdge"
      class="edge-summary"
    >
      <span class="mono">{{ selectedEdge.source }}</span>
      <span class="edge-conn-type">{{ selectedEdge.connType }}</span>
      <span class="mono">{{ selectedEdge.target }}</span>
    </div>
    <template v-else-if="selectedNodeId">
      <GraphFlowControls
        v-if="flow"
        class="sidebar-reading"
        v-bind="flow"
        @update:reach="$emit('update:reach', $event)"
        @toggle-flow="$emit('toggle-flow')"
      />
      <AssuranceNodeDetail :node-id="selectedNodeId" />
    </template>
    <div
      v-else
      class="sidebar-empty"
    >
      Click a node or edge to view details
    </div>
  </aside>
</template>

<style scoped>
.graph-sidebar {
  width: 320px; background: var(--surface); border-left: 1px solid var(--border);
  overflow-y: auto; flex-shrink: 0;
}
.sidebar-title { font-size: 14px; font-weight: 600; color: var(--text-2); margin: 16px; }
.sidebar-empty { font-size: 13px; color: var(--muted); margin: 0 16px; }
.sidebar-reading { margin: 0 16px 12px; }
.edge-summary {
  display: flex; flex-direction: column; gap: 4px; margin: 0 16px;
  font-size: 12px; color: var(--text-2);
}
.edge-conn-type { color: var(--muted); font-style: italic; }
.mono { font-family: monospace; }
</style>
