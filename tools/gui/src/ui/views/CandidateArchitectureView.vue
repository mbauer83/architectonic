<script setup lang="ts">
import { diagramsHostingCandidates } from '../composables/useDiagramTypeCapabilities'
/**
 * One candidate architecture, read on its own: its operations against the base chosen in *against*
 * (by default what it stacks on), the "model moved" band when the model moved under them, and the
 * candidate drawn on a diagram the reader chooses — marked with what it changes, or sketched with the
 * diagram editor. The same components a stress analysis reads its candidates with; nothing here knows
 * of analyses. A candidate is drawn on the diagram its stack names, else on a view generated from its
 * scope; another can be chosen (`?diagram=`), which is presentation: a candidate records operations on
 * the model, not on any one picture of it. *Compare with…* opens a comparison holding this candidate,
 * on the same diagram, for others to be added to.
 */
import { computed, inject, onMounted, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import type { DiagramSummary } from '../../domain'
import { stableEntityId } from '../../domain/artifactId'
import type { Marks } from '../../domain/candidates/elementMarks'
import { outsideReachNote } from '../../domain/candidates/outsideReach'
import { diffMarks, framedMarks } from '../../domain/candidates/elementMarks'
import { modelServiceKey, toastKey } from '../keys'
import { candidateCompareRoute, candidateDetailRoute, candidateListRoute } from '../router/artifactRoutes'
import { useCandidates } from '../composables/useCandidates'
import { useComposedDrawing } from '../composables/useComposedDrawing'
import { useCandidateApply } from '../composables/useCandidateApply'
import { useCandidateTargetState } from '../composables/useCandidateTargetState'
import AbandonCandidate from '../components/candidates/AbandonCandidate.vue'
import ApplyCandidate from '../components/candidates/ApplyCandidate.vue'
import CandidateTargetState from '../components/candidates/CandidateTargetState.vue'
import CandidateResiduality from '../components/candidates/CandidateResiduality.vue'
import CandidateOperations from '../components/candidates/CandidateOperations.vue'
import CandidateCanvas from '../components/candidates/CandidateCanvas.vue'
import MarkedCanvas from '../components/candidates/MarkedCanvas.vue'
import ModelMovedBanner from '../components/candidates/ModelMovedBanner.vue'
import SaveAsDiagram from '../components/candidates/SaveAsDiagram.vue'
import StackCandidate from '../components/candidates/StackCandidate.vue'
import PermittedButton from '../components/PermittedButton.vue'

const svc = inject(modelServiceKey)!
const toast = inject(toastKey, () => undefined)
const route = useRoute()
const router = useRouter()
const candidateId = computed(() => String(route.params.artifactId))
/** The diagram the reader chose to draw on instead of the one the candidate names; empty for that one. */
const chosenDiagram = computed(() => (typeof route.query.diagram === 'string' ? route.query.diagram : ''))
const candidates = useCandidates(svc, { scopeDiagram: () => chosenDiagram.value })
/** The picture with the candidate drawn as it composes, as its sketch draws it. */
const { drawing, composing } = useComposedDrawing(svc, () => candidates.comparison.value)
/** The stored diagram the candidate is drawn on; empty where it is drawn as a generated view, or not at all. */
const diagramId = computed(() => chosenDiagram.value || candidates.comparison.value?.drawing?.artifact_id || '')

const diagrams = shallowRef<readonly DiagramSummary[]>([])
/** The diagrams a candidate may be drawn on. */
const listDiagrams = async () => {
  diagrams.value = await diagramsHostingCandidates(svc)
}
const summary = computed(() => candidates.all.value.find((one) => one.id === candidateId.value) ?? null)
const loaded = ref(false)
const drawOn = (id: string) => {
  void router.replace({ query: id ? { diagram: id } : {} })
}

/** The element a row of the operations table is about, framed on the picture. */
const framed = ref<string | null>(null)
const marks = computed((): Marks => new Map([
  ...diffMarks(candidates.comparison.value),
  ...(framed.value ? framedMarks([framed.value], 'The row selected on the left') : new Map()),
]))
/** A name the comparison does not give: the id as it is. */
const nameOf = (id: string): string => id

/** Drawn on a view generated from its scope: there is a picture, and no stored diagram behind it. */
const generated = computed(() => !chosenDiagram.value && !!candidates.comparison.value?.drawing
  && !candidates.comparison.value.drawing.artifact_id)
/** *Save as diagram…*: the generated view kept as a diagram, an explicit act of its own. */
const offering = ref(false)

/** A candidate is sketched on its own picture, which needs no stored diagram. */
const sketching = ref(false)
const sketch = () => { sketching.value = true }
const savedAsDiagram = async () => {
  offering.value = false
  toast(`Saved the view as a diagram; ${summary.value?.name ?? candidateId.value} is drawn on it.`)
  await Promise.all([listDiagrams(), candidates.load()])
  await candidates.compareWith(candidates.against.value)
}
const recorded = () => candidates.compareWith(candidates.against.value)
const doneSketching = async () => {
  sketching.value = false
  await recorded()
}

const rebasing = ref(false)
const rebase = async () => {
  rebasing.value = true
  if (await candidates.rebase(candidateId.value)) {
    toast(`Re-based ${summary.value?.name ?? candidateId.value} on the model as it stands now.`)
  }
  rebasing.value = false
}

const apply = useCandidateApply(svc, () => { void applied('to the model; it is integrated') })
/** A candidate in the model as a target state is applied by moving that into the baseline, not again. */
const target = useCandidateTargetState(svc, (write) => {
  void applied({
    apply: 'as a target state beside the baseline',
    move: 'by moving its target state into the baseline; it is integrated',
    withdraw: 'no longer: its target state is withdrawn and it is a draft again',
  }[write])
})
const applicable = computed(() => (summary.value?.state === 'draft' || summary.value?.state === 'candidate')
  && target.standing.value === 'none')
const applied = async (how: string) => {
  toast(`Applied ${summary.value?.name ?? candidateId.value} ${how}.`)
  await candidates.load()
  await candidates.compareWith(candidates.against.value)
}

const stacked = (id: string) => router.push({ path: candidateDetailRoute(id), query: route.query })

const abandoning = ref(false)
const abandoned = (how: 'Rejected' | 'Deleted') => {
  toast(`${how} ${summary.value?.name ?? candidateId.value}.`)
  void (how === 'Deleted' ? router.push(candidateListRoute()) : candidates.compareWith(candidates.against.value))
}

const read = async () => {
  sketching.value = false
  offering.value = false
  framed.value = null
  apply.close()
  target.close()
  abandoning.value = false
  await Promise.all([candidates.select(candidateId.value), target.load(candidateId.value)])
}
watch(candidateId, read)
watch(chosenDiagram, async () => {
  sketching.value = false
  await candidates.compareWith(candidates.against.value)
})
onMounted(async () => {
  await Promise.all([listDiagrams(), candidates.load()])
  await read()
  loaded.value = true
})
</script>

<template>
  <div class="workbench page">
    <div class="page-hdr">
      <RouterLink
        class="back"
        :to="candidateListRoute()"
      >
        ← Candidate architectures
      </RouterLink>
      <h1>{{ summary?.name ?? candidateId }}</h1>
      <span v-if="summary?.outside_reach" class="outside-reach" data-testid="outside-reach">
        {{ outsideReachNote(summary.outside_reach) }}</span>
      <div class="hdr-acts">
        <StackCandidate
          v-if="summary"
          :candidates="candidates"
          :candidate-id="candidateId"
          :name="summary.name"
          @stacked="stacked"
        />
        <RouterLink
          v-if="summary"
          class="btn btn-sm"
          data-testid="compare-with"
          :to="candidateCompareRoute([candidateId], diagramId)"
        >
          Compare with…
        </RouterLink>
        <PermittedButton
          v-if="summary && applicable"
          operation="candidates_apply_candidate"
          class="btn btn-sm"
          data-testid="apply-to-model"
          :disabled="apply.busy.value"
          @click="apply.open(candidateId)"
        >
          Apply to the model…
        </PermittedButton>
        <PermittedButton
          v-if="summary && applicable"
          operation="candidates_apply_candidate_as_target_state"
          class="btn btn-sm"
          data-testid="apply-as-target-state"
          :disabled="target.busy.value"
          @click="target.open('apply', candidateId)"
        >
          Apply as a target state…
        </PermittedButton>
        <button
          v-if="summary && target.known.value"
          type="button"
          class="btn btn-sm"
          data-testid="abandon-candidate"
          @click="abandoning = true"
        >
          Abandon…
        </button>
      </div>
    </div>
    <AbandonCandidate
      v-if="summary && abandoning"
      :candidates="candidates"
      :target="target"
      :candidate-id="summary.id"
      :name="summary.name"
      :state="summary.state"
      @rejected="abandoned('Rejected')"
      @deleted="abandoned('Deleted')"
      @close="abandoning = false"
    />
    <div class="meta">
      <span class="badge">candidate architecture</span>
      <label>Drawn on
        <select
          :value="diagramId"
          data-testid="draw-on"
          @change="drawOn(($event.target as HTMLSelectElement).value)"
        >
          <option value="">its own picture</option>
          <option
            v-for="one in diagrams"
            :key="one.artifact_id"
            :value="one.artifact_id"
          >{{ one.name }}</option>
        </select>
      </label>
      <button
        v-if="generated && applicable && !offering"
        type="button"
        class="btn btn-sm"
        data-testid="offer-save-as-diagram"
        @click="offering = true"
      >
        Save as diagram…
      </button>
    </div>
    <SaveAsDiagram
      v-if="summary && offering"
      :candidate-id="summary.id"
      :name="summary.name"
      @saved="savedAsDiagram"
      @cancel="offering = false"
    />
    <CandidateResiduality
      v-if="summary"
      :candidate-id="summary.id"
    />
    <p
      v-if="loaded && !summary"
      class="err"
      role="alert"
    >
      No candidate architecture {{ candidateId }}.
    </p>
    <p
      v-else-if="candidates.error.value && !candidates.comparison.value"
      class="err"
      role="alert"
    >
      {{ candidates.error.value }}
    </p>
    <ApplyCandidate
      v-if="summary && apply.preview.value?.candidate === summary.id"
      :apply="apply"
      :name="summary.name"
    />
    <p
      v-else-if="apply.error.value"
      class="err"
      role="alert"
    >
      {{ apply.error.value }}
    </p>
    <CandidateTargetState
      v-if="summary"
      :target="target"
      :candidate-id="summary.id"
      :name="summary.name"
    />
    <ModelMovedBanner
      v-if="summary && candidates.comparison.value?.candidate === summary.id"
      :name="summary.name"
      :standing="candidates.comparison.value.standing"
      :busy="rebasing"
      @rebase="rebase"
    />
    <div
      v-if="summary"
      class="ws"
    >
      <section
        class="pane card"
        aria-label="Operations"
      >
        <CandidateOperations
          :candidates="candidates"
          role="candidate architecture"
          :name-of="nameOf"
          :framed="framed"
          @frame="framed = $event && stableEntityId($event)"
          @sketch="sketch"
        />
      </section>
      <section aria-label="Canvas">
        <CandidateCanvas
          v-if="sketching"
          :key="summary.id"
          :candidate-id="summary.id"
          :name="summary.name"
          role="Candidate architecture"
          :changed="diffMarks(candidates.comparison.value)"
          @recorded="recorded"
          @done="doneSketching"
        />
        <MarkedCanvas
          v-else
          :diagram-id="diagramId"
          :drawing="drawing"
          :composing="composing"
          :marks="marks"
          hint="Select a row to frame its element, or an element to find its rows · Scroll to zoom · Drag to pan"
          empty-text="No diagram to draw: choose one above."
          @pick="framed = framed === $event ? null : $event"
        />
        <p class="legend">
          + added · ~ changed — a field differs · − removed, drawn as a faded dashed ghost
        </p>
      </section>
    </div>
  </div>
</template>

<style scoped>
.page { padding: 16px 24px; }
/* The title keeps its own width and the actions, together, wrap beneath it rather than squeeze it onto two lines. */
.page-hdr { display: flex; flex-wrap: wrap; gap: 8px 10px; align-items: center; }
.page-hdr h1 { flex: 1 0 auto; max-width: 100%; font-size: 20px; margin: 0; overflow-wrap: anywhere; }
.hdr-acts { display: flex; flex-wrap: wrap; gap: 8px 10px; align-items: center; max-width: 100%; }
.back { color: var(--muted); text-decoration: none; font-size: 13px; }
.page-hdr a.btn { text-decoration: none; }
.meta {
  display: flex; flex-wrap: wrap; gap: 6px 10px; align-items: center; margin: 8px 0 8px; font-size: 12px;
  color: var(--muted);
}
/* As wide as the longest diagram name, so the one chosen is whole; never wider than the row. */
.meta label { min-width: 0; max-width: 100%; }
.meta select { font: inherit; margin-left: 4px; max-width: 100%; }
.badge { background: var(--accent-soft); color: var(--accent-strong); border-radius: 3px; padding: 2px 8px; }
.err { color: var(--danger-strong); font-size: 12.5px; }
.hint { color: var(--muted); font-size: 12px; padding: 6px 10px; margin: 0; }
.ws { display: grid; grid-template-columns: minmax(440px, 46%) minmax(0, 1fr); gap: 12px; align-items: start; }
.pane { min-width: 0; }
.legend { font-size: 11.5px; color: var(--text-2); margin: 4px 2px; }
@media (max-width: 1100px) { .ws { grid-template-columns: minmax(0, 1fr); } }
</style>
<style src="../components/candidates/workbench.css"></style>
