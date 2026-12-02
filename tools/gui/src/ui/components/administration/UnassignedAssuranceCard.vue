<script setup lang="ts">
/**
 * The assurance items that record no engagement — made before items recorded one — and the act that
 * gives the ones the administrator may read to one engagement. Until then, where several engagements are
 * served, only people who read every engagement see them. The act cannot be taken back: a recorded
 * engagement is never moved, so it is confirmed first.
 */
import { computed, onMounted, ref } from 'vue'
import { refusalMessage } from '../../../adapters/http/accessClient'
import {
  assignUnassigned, countUnassignedNodes, listUnassignedAnalyses,
} from '../../../adapters/http/assuranceEngagementClient'
import { listEngagements } from '../../../adapters/http/engagementsClient'
import type { AssuranceAnalysisRecord, EngagementAssignment } from '../../../domain/schemas/assurance-analyses'
import ConfirmDialog from '../ConfirmDialog.vue'

const analyses = ref<readonly AssuranceAnalysisRecord[] | null>(null)
const nodes = ref(0)
/** The reader sees only part of the store: above their clearance, or above this connection's level. */
const limited = ref(false)
const engagements = ref<readonly string[]>([])
const chosen = ref('')
const failure = ref<string | null>(null)
const done = ref<string | null>(null)
const busy = ref(false)
const confirming = ref(false)

const counted = (count: number, one: string, many: string): string => `${count} ${count === 1 ? one : many}`
const nothing = computed(() => analyses.value !== null && analyses.value.length === 0 && nodes.value === 0)
const summary = computed(() => (analyses.value === null
  ? ''
  : `${counted(analyses.value.length, 'analysis', 'analyses')} and ${counted(nodes.value, 'node', 'nodes')}`
    + ' record no engagement.'))

/** What the assignment did, including what it left because it lies above the administrator's own view. */
const assignedSaying = (made: EngagementAssignment): string => {
  const edges = made.edges_assigned > 0 ? ` and ${counted(made.edges_assigned, 'edge', 'edges')}` : ''
  const given = made.assigned + made.edges_assigned > 0
    ? `Gave ${counted(made.assigned, 'item', 'items')}${edges} to ${made.engagement}.`
    : `No item with no engagement is within your view, so nothing was given to ${made.engagement}.`
  const one = made.outside_view === 1
  const left = made.outside_view > 0
    ? ` ${counted(made.outside_view, 'item', 'items')} above what you may read`
      + ` ${one ? 'was left as it was' : 'were left as they were'}.`
    : ''
  return given + left
}

const load = async (): Promise<void> => {
  const [listed, counting, served] = await Promise.allSettled([
    listUnassignedAnalyses(), countUnassignedNodes(), listEngagements(),
  ])
  if (listed.status === 'rejected') {
    failure.value = refusalMessage(listed.reason)
    return
  }
  analyses.value = listed.value
  nodes.value = counting.status === 'fulfilled' ? counting.value.total : 0
  limited.value = counting.status === 'fulfilled' && counting.value.limited
  if (served.status === 'fulfilled') {
    engagements.value = served.value
      .filter((engagement) => !engagement.pending_upgrade)
      .map((engagement) => engagement.name)
    if (!engagements.value.includes(chosen.value)) chosen.value = engagements.value[0] ?? ''
  }
}

const assign = async (): Promise<void> => {
  confirming.value = false
  failure.value = null
  busy.value = true
  try {
    const made = await assignUnassigned(chosen.value)
    done.value = assignedSaying(made)
    await load()
  } catch (error) {
    failure.value = refusalMessage(error)
  } finally {
    busy.value = false
  }
}

onMounted(load)
</script>

<template>
  <section
    class="card form unassigned"
    data-testid="unassigned-assurance"
  >
    <h2 class="section-title unassigned__title">
      Items with no engagement
    </h2>
    <p class="unassigned__lead">
      Analyses and nodes made before items recorded their engagement have none. Where several engagements are
      served, only people who read every engagement see them until they are given to one.
    </p>
    <p
      v-if="nothing"
      class="notice"
      data-testid="unassigned-none"
    >
      Every assurance item you may read records its engagement.
    </p>
    <template v-else-if="analyses">
      <p
        class="unassigned__count"
        data-testid="unassigned-count"
      >
        {{ summary }}
      </p>
      <ul
        v-if="analyses.length > 0"
        class="unassigned__list"
        data-testid="unassigned-analyses"
      >
        <li
          v-for="analysis in analyses"
          :key="analysis.analysis_id"
        >
          <strong>{{ analysis.name }}</strong> <span class="muted">· {{ analysis.method }} · {{ analysis.tlp }}</span>
        </li>
      </ul>
      <label class="field">
        <span>Engagement</span>
        <select
          v-model="chosen"
          name="engagement"
        >
          <option
            v-for="engagement in engagements"
            :key="engagement"
            :value="engagement"
          >{{ engagement }}</option>
        </select>
      </label>
      <div class="actions">
        <button
          type="button"
          class="btn btn--primary"
          :disabled="busy || chosen === ''"
          @click="confirming = true"
        >
          Give them to {{ chosen || 'an engagement' }}…
        </button>
      </div>
    </template>
    <p
      v-if="limited"
      class="field-hint"
      data-testid="unassigned-limited"
    >
      Items above your clearance, or above the level served over this connection, are not counted here, and
      giving the items to an engagement leaves those as they are.
    </p>
    <p
      v-if="failure"
      class="field-error"
      role="alert"
    >
      {{ failure }}
    </p>
    <p
      v-if="done"
      class="field-hint"
      role="status"
    >
      {{ done }}
    </p>
    <ConfirmDialog
      v-if="confirming"
      :title="`Give the items with no engagement to ${chosen}?`"
      :confirm-label="`Give them to ${chosen}`"
      :busy="busy"
      @cancel="confirming = false"
      @confirm="assign"
    >
      <p>
        {{ summary }} Each is given {{ chosen }}, and its readers see it from then on. A recorded engagement is
        never moved, so this cannot be taken back.
      </p>
    </ConfirmDialog>
  </section>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.unassigned { max-width: 640px; }
.unassigned__title { margin-top: 0; }
.unassigned__lead, .unassigned__count { margin: 0; font-size: 13px; }
.unassigned__list { margin: 0; padding-left: 18px; font-size: 13px; display: flex; flex-direction: column; gap: 4px; }
</style>
