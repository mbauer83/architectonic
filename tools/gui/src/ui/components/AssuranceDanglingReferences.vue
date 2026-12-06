<script setup lang="ts">
/**
 * The assurance references, of the nodes this reader may see, whose architecture element no longer
 * exists: the verification's report, held by node. Each node's references are shown by the reference list
 * the node page uses, so removing one or moving them to the element that replaced it is the same act here.
 * Silent when nothing dangles, when no architecture model is loaded, and when the report cannot be read.
 */
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { readArchitectureReferences } from '../../adapters/http/assuranceArchRefClient'
import type { AssuranceArchRefRecord } from '../../domain/schemas/assurance-arch-refs'
import { assuranceNodeDetailRoute } from '../router/artifactRoutes'
import AssuranceArchRefList from './AssuranceArchRefList.vue'
import { danglingSummary, holdersOf } from './AssuranceDanglingReferences.helpers'

const dangling = ref<readonly AssuranceArchRefRecord[]>([])
const holders = computed(() => holdersOf(dangling.value))

async function load() {
  try {
    dangling.value = (await readArchitectureReferences())?.dangling_refs ?? []
  } catch {
    dangling.value = []
  }
}

onMounted(() => { void load() })
</script>

<template>
  <section
    v-if="holders.length"
    class="dangling"
    aria-label="Dangling architecture references"
  >
    <details>
      <summary class="dangling__summary">
        {{ danglingSummary(holders) }}
      </summary>
      <div
        v-for="holder in holders"
        :key="holder.nodeId"
        class="dangling__holder"
      >
        <RouterLink
          :to="assuranceNodeDetailRoute(holder.nodeId)"
          class="dangling__node"
        >
          {{ holder.nodeId }}
        </RouterLink>
        <AssuranceArchRefList
          :node-id="holder.nodeId"
          :refs="[...holder.refs]"
          @changed="load"
        />
      </div>
    </details>
  </section>
</template>

<style scoped>
.dangling { margin: 8px 0; border-left: 3px solid var(--warn-border); padding-left: 8px; }
.dangling__summary { cursor: pointer; font-size: 13px; color: var(--text-2); }
.dangling__holder { margin-top: 6px; }
.dangling__node { font-family: monospace; font-size: 12px; color: var(--accent); }
</style>
