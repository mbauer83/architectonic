<script setup lang="ts">
import { entityDetailRoute } from '../router/artifactRoutes'
import { computed, inject, watch } from 'vue'
import { RouterLink } from 'vue-router'
import type { GraphEdge } from '../composables/useForceGraph'
import type { ConnectionItemSummary } from '../../domain'
import { friendlyEntityName } from '../views/GraphExploreView.helpers'
import { modelServiceKey } from '../keys'
import { useWitnessChain } from '../composables/useWitnessChain'
import DerivedMark from './DerivedMark.vue'

/** Detail-panel content for a selected graph edge: type, endpoints, description, and —
 * for a derived connection — its provenance (certainty, modeled hop count, and the
 * witness chain, read for this connection from its `via_connection_ids` the way the
 * layered view's popover reads it, with every entity addressable). An execution no longer
 * carries every row's ordered chain. A derived edge whose chain could not be reconstructed
 * says so explicitly. */
const props = defineProps<{
  edge: GraphEdge
  summary: ConnectionItemSummary | null
}>()

const isDerived = computed(() => props.summary?.certainty != null)
const svc = inject(modelServiceKey)!
const chain = useWitnessChain(svc)

watch(
  () => props.summary,
  (summary) => {
    if (summary?.certainty != null) void chain.load(summary.source, summary.target, summary.via_connection_ids)
    else chain.clear()
  },
  { immediate: true },
)
</script>

<template>
  <div class="detail-field">
    <label>Connection type</label><span class="detail-value mono">{{ edge.connType }}</span>
  </div>
  <div
    v-if="edge.srcMultiplicity || edge.tgtMultiplicity"
    class="detail-field"
  >
    <label>Multiplicity</label>
    <span class="detail-value mono">
      {{ edge.srcMultiplicity || '?' }} → {{ edge.tgtMultiplicity || '?' }}
    </span>
  </div>
  <div class="detail-field">
    <label>Source</label>
    <RouterLink
      :to="entityDetailRoute(edge.source)"
      class="detail-value detail-link"
    >
      {{ friendlyEntityName(edge.source) }}
    </RouterLink>
  </div>
  <div class="detail-field">
    <label>Target</label>
    <RouterLink
      :to="entityDetailRoute(edge.target)"
      class="detail-value detail-link"
    >
      {{ friendlyEntityName(edge.target) }}
    </RouterLink>
  </div>
  <div class="detail-field">
    <label>Provenance</label>
    <span
      v-if="!isDerived"
      class="detail-value"
    >modeled connection<template v-if="summary?.relationship_standing === 'derived'">
      · <DerivedMark />
    </template></span>
    <span
      v-else
      class="detail-value"
    >derived ({{ summary?.certainty }}), {{ summary?.hops }} modeled hops</span>
  </div>
  <div
    v-if="isDerived"
    class="detail-content"
  >
    <label>Witness chain</label>
    <div
      v-if="chain.loading.value"
      class="state-msg"
    >
      Loading witness chain…
    </div>
    <p
      v-else-if="chain.segments.value.length > 0 && !chain.broken.value"
      class="witness-prose"
    >
      <template
        v-for="(segment, index) in chain.segments.value"
        :key="index"
      >
        <RouterLink
          v-if="segment.entityId"
          :to="entityDetailRoute(segment.entityId)"
          class="detail-link"
        >
          {{ segment.text }}
        </RouterLink>
        <span v-else>{{ segment.text }}</span>
      </template>
    </p>
    <div
      v-else
      class="witness-unavailable"
    >
      witness chain unavailable — an underlying modeled connection may have changed since
      this relationship was derived
    </div>
  </div>
  <div
    v-if="edge.description?.trim()"
    class="detail-content"
  >
    <label>Description</label>
    <div class="content-body">
      {{ edge.description.trim() }}
    </div>
  </div>
</template>

<style scoped>
.detail-field { display: flex; flex-direction: column; gap: 2px; margin-bottom: 10px; }
.detail-field label, .detail-content label { font-size: 10.5px; text-transform: uppercase; letter-spacing: .04em; color: var(--faint); }
.detail-value { font-size: 13px; color: var(--text); }
.detail-value.mono, .mono { font-family: ui-monospace, monospace; font-size: 12px; }
.detail-link { color: var(--accent); text-decoration: none; }
.detail-link:hover { text-decoration: underline; }
.detail-content { margin-bottom: 10px; }
.content-body { font-size: 12.5px; color: var(--text-2); white-space: pre-wrap; }
.witness-prose { margin: 4px 0 0; font-size: 12.5px; color: var(--text-2); line-height: 1.6; }
.state-msg { font-size: 12px; color: var(--muted); }
.witness-unavailable { font-size: 12px; color: var(--warn-text); }
</style>
