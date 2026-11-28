<script setup lang="ts">
import { apiUrl } from '../../adapters/http/apiAddress'
/**
 * The failure-mode wizard: onboarding for a first analysis.
 *
 * Its job is to make one component's five cells finishable in a sitting, so it shows what is
 * *left* rather than what has been done, and it lands a returning author on the first step with
 * anything outstanding. The matrix, not this, is where returning users work — a single cell never
 * requires stepping through here to reach.
 *
 * Every relation offered is one the ontology registers, and the linking affordance is the shared
 * one. Both matter: a wizard here once declared a relation that did not exist, and its step had no
 * linking UI at all, so the chain it was supposed to close could not be closed.
 */
import { walkEveryPage } from '../../adapters/http/pageWalk'
import { computed, onMounted, ref, watch } from 'vue'
import AssuranceRelationLinker from '../components/AssuranceRelationLinker.vue'
import { failureGuidewordLabel } from '../lib/failureGuidewords'
import {
  FMEA_STEPS,
  firstIncompleteStep,
  fmeaMatrixAnalysisId,
  relationSatisfied,
  remainingGuidewords,
} from './AssuranceFmeaWizard.helpers'
import type { WizardEdge, WizardNode } from './AssuranceFmeaWizard.helpers'
import { ASSURANCE_BROWSE_PATH } from '../router/assuranceRoutes'
import { assuranceAnalysisMethodRoute } from '../router/artifactRoutes'

const stepKey = ref('component')
const nodes = ref<WizardNode[]>([])
const edges = ref<WizardEdge[]>([])
const guidance = ref<Record<string, string>>({})
const locked = ref(false)

const step = computed(() => FMEA_STEPS.find((s) => s.key === stepKey.value) ?? FMEA_STEPS[0])
const remaining = computed(() => remainingGuidewords(nodes.value))
const failureModes = computed(() => nodes.value.filter((n) => n.node_type === 'failure-mode'))

// The matrix is scoped to an analysis since 0.2.0. Falls back to browse when the recorded modes
// name no single one — the list is a true answer where an arbitrary matrix would be a wrong one.
const matrixRoute = computed(() => {
  const analysisId = fmeaMatrixAnalysisId(nodes.value)
  return analysisId === null ? ASSURANCE_BROWSE_PATH : assuranceAnalysisMethodRoute(analysisId, 'fmea')
})

const relationTargets = computed(() => {
  const wanted = step.value.relation?.targetType
  return wanted ? nodes.value.filter((n) => n.node_type === wanted) : []
})

async function loadGuidance(topic: string) {
  if (!topic) return
  const resp = await fetch(apiUrl(`/api/assurance/guidance/${encodeURIComponent(topic)}`))
  if (resp.ok) guidance.value = await resp.json() as Record<string, string>
}

async function loadModel() {
  const read = await walkEveryPage<WizardNode>(apiUrl('/api/assurance/nodes'))
  if (!read.ok && read.status === 423) { locked.value = true; return }
  if (read.ok) nodes.value = read.items
  const edgeRead = await walkEveryPage<WizardEdge>(apiUrl('/api/assurance/edges'))
  if (edgeRead.ok) edges.value = edgeRead.items
  stepKey.value = firstIncompleteStep(nodes.value, edges.value)
}

async function createEdge(sourceId: string, targetId: string, connType: string) {
  await fetch(apiUrl('/api/assurance/edges'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ source_id: sourceId, target_id: targetId, conn_type: connType }),
  })
  await loadModel()
}

onMounted(() => { void loadModel(); void loadGuidance(step.value.guidanceTopic) })
watch(step, (s) => { void loadGuidance(s.guidanceTopic) })
</script>

<template>
  <section class="wiz">
    <h1 class="wiz-title">
      Failure-mode analysis
    </h1>

    <p
      v-if="locked"
      class="wiz-note"
    >
      The assurance store is locked.
    </p>

    <template v-else>
      <nav class="wiz-steps">
        <button
          v-for="s in FMEA_STEPS"
          :key="s.key"
          type="button"
          class="wiz-step"
          :class="{ 'wiz-step-active': s.key === stepKey }"
          @click="stepKey = s.key"
        >
          {{ s.label }}
        </button>
      </nav>

      <aside
        v-if="guidance.what"
        class="wiz-guidance"
      >
        <h2 class="wiz-guidance-title">
          {{ guidance.step }}
        </h2>
        <p>{{ guidance.what }}</p>
        <p><strong>Why.</strong> {{ guidance.why }}</p>
        <p><strong>How.</strong> {{ guidance.how }}</p>
      </aside>

      <div
        v-if="stepKey === 'failure-modes'"
        class="wiz-body"
      >
        <p v-if="remaining.length">
          Still to examine:
          <span
            v-for="slug in remaining"
            :key="slug"
            class="wiz-chip"
          >{{ failureGuidewordLabel(slug) }}</span>
        </p>
        <p v-else>
          Every guideword has been examined for this component.
        </p>
      </div>

      <div
        v-else-if="step.relation"
        class="wiz-body"
      >
        <ul class="wiz-list">
          <li
            v-for="node in failureModes"
            :key="node.node_id"
            class="wiz-item"
          >
            <span class="wiz-item-name">{{ node.name }}</span>
            <AssuranceRelationLinker
              :conn-type="step.relation.connType"
              :target-label="step.relation.targetLabel"
              :linked="relationSatisfied(node, step.relation, edges)"
              :targets="relationTargets"
              @link="(targetId: string) => createEdge(node.node_id, targetId, step.relation!.connType)"
            />
          </li>
        </ul>
      </div>

      <div
        v-else-if="stepKey === 'factors'"
        class="wiz-body"
      >
        <p>
          Severity and detectability are derived from what you linked in the previous steps.
          Occurrence is asked for only where it could change the priority — many rows need no
          numeric input at all. Record factors on the
          <RouterLink :to="matrixRoute">
            matrix
          </RouterLink>, where each row shows what it still needs.
        </p>
      </div>

      <div
        v-else
        class="wiz-body"
      >
        <p>
          {{ failureModes.length }} failure mode(s) recorded. The
          <RouterLink :to="matrixRoute">
            matrix
          </RouterLink>
          is where they are reviewed and rated from here on.
        </p>
      </div>
    </template>
  </section>
</template>

<style scoped>
.wiz { padding: 20px; max-width: 80ch; }
.wiz-title { font-size: 20px; margin: 0 0 12px; }
.wiz-note { font-size: 13px; color: var(--text-2); }
.wiz-steps { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 14px; }
.wiz-step {
  font-size: 12px;
  padding: 5px 10px;
  border: 1px solid var(--border-strong);
  border-radius: 5px;
  background: var(--canvas);
  cursor: pointer;
}
.wiz-step-active { border-color: var(--accent); background: var(--accent-soft); font-weight: 600; }
.wiz-guidance {
  font-size: 13px;
  color: var(--text-2);
  background: var(--canvas);
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 10px 12px;
  margin-bottom: 14px;
}
.wiz-guidance-title { font-size: 13px; font-weight: 600; margin: 0 0 6px; }
.wiz-guidance p { margin: 0 0 6px; }
.wiz-body { font-size: 13px; }
.wiz-chip {
  display: inline-block;
  font-size: 12px;
  background: var(--indigo-soft);
  color: var(--indigo-text);
  border-radius: 4px;
  padding: 2px 7px;
  margin: 0 4px;
}
.wiz-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; }
.wiz-item { display: flex; align-items: center; gap: 10px; }
.wiz-item-name { flex: 1; }
</style>
