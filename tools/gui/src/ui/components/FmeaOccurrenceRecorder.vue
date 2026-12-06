<script setup lang="ts">
import { apiUrl } from '../../adapters/http/apiAddress'
import { walkPagesBy } from '../../adapters/http/pageWalk'
/**
 * Recording one occurrence judgement against the basis it was made on.
 *
 * Occurrence is the only factor nobody can derive — severity and detectability come from the
 * hazard chain and the detection controls, and return on their own when the model moves. So this is
 * the one place a person's judgement enters the matrix, and it is asked for only where it could
 * change the priority band.
 *
 * The cited facts are shown and the rationale is pre-filled from them; the **value is never
 * pre-filled**, and no member of the scale is presented as a default or a suggestion. Pre-filling a
 * rank would make the judgement the tool's and the rationale the person's, which is backwards.
 *
 * The basis digest travels with the submission because a judgement applies only while what it cited
 * still holds. Filed without it, the assessment is retained and never applies, and the row stays
 * undecidable however carefully it was judged.
 *
 * The facts are the failure mode's own factor read (`GET /api/assurance/nodes/{id}/factors`), which
 * states them a page at a time; a matrix page states the first page of each entry. A hub's draft is
 * quoted whole only here, where someone is about to judge from it, by reading every page.
 */
import { computed, onMounted, ref } from 'vue'
import {
  citedFacts,
  factorRequestBody,
  initialDraft,
  isSubmittable,
  RATIONALE_PAGES,
  recorderErrorMessage,
} from './FmeaOccurrenceRecorder.helpers'
import type { FailureModeView } from '../views/AssuranceFmeaView.helpers'

const props = defineProps<{
  failureMode: FailureModeView
  scale: readonly string[]
}>()

const emit = defineEmits<{ recorded: []; cancelled: [] }>()

// Who made the judgement is not asked for: the server records it, so no client can attribute a
// judgement to someone else.
/** What the model already knows about the failure mode's element, one fact per line; read on open. */
const rationaleDraft = ref('')
const draft = ref(initialDraft(''))
const error = ref('')
const saving = ref(false)
const facts = computed(() => citedFacts(rationaleDraft.value))

onMounted(async () => {
  // Every page: the read states the evidence a page of facts at a time, and a hub's runs to hundreds.
  const address = apiUrl(`/api/assurance/nodes/${encodeURIComponent(props.failureMode.node_id)}/factors`)
  const walked = await walkPagesBy(address, RATIONALE_PAGES).catch(() => null)
  if (!walked?.ok) return
  rationaleDraft.value = walked.items.join('\n')
  // Pre-filled only while nobody has written anything: the facts are an offer, never an overwrite.
  if (!draft.value.justification) draft.value = { ...draft.value, ...initialDraft(rationaleDraft.value) }
})
const submittable = computed(() => isSubmittable(draft.value))

async function save() {
  error.value = ''
  saving.value = true
  try {
    // POST to the failure mode's own assessment series: this appends a revision rather than
    // replacing a value, and the node is the address rather than a field of the body.
    const resp = await fetch(
      apiUrl(`/api/assurance/nodes/${encodeURIComponent(props.failureMode.node_id)}/factor-assessments`), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(factorRequestBody(props.failureMode, draft.value)),
    })
    if (!resp.ok) {
      const body = await resp.json().catch(() => null) as { errors?: { message: string }[] } | null
      error.value = recorderErrorMessage(resp.status, body)
      return
    }
    emit('recorded')
  } catch {
    error.value = 'The judgement could not be sent. Check the connection and try again.'
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <form
    class="occ"
    @submit.prevent="save"
  >
    <p class="occ__lead">
      How often would this happen? Severity and detectability are already derived; this is the one
      judgement the model cannot make.
    </p>

    <div
      v-if="facts.length"
      class="occ__facts"
    >
      <span class="occ__facts-heading">What the model already knows</span>
      <ul>
        <li
          v-for="fact in facts"
          :key="fact"
        >
          {{ fact }}
        </li>
      </ul>
    </div>

    <label class="occ__row">
      <span>Occurrence</span>
      <select
        v-model="draft.value"
        class="occ__value"
        required
      >
        <!-- No default member: an empty selection is the honest starting state. -->
        <option value="">
          —
        </option>
        <option
          v-for="member in scale"
          :key="member"
          :value="member"
        >
          {{ member }}
        </option>
      </select>
    </label>

    <label class="occ__row occ__row--wide">
      <span>Rationale</span>
      <textarea
        v-model="draft.justification"
        class="occ__justification"
        rows="4"
        required
      />
    </label>

    <p
      v-if="error"
      class="occ__error"
      role="alert"
    >
      {{ error }}
    </p>

    <div class="occ__actions">
      <button
        type="button"
        class="occ__cancel"
        @click="emit('cancelled')"
      >
        Cancel
      </button>
      <button
        type="submit"
        class="occ__save"
        :disabled="!submittable || saving"
      >
        Record occurrence
      </button>
    </div>
  </form>
</template>

<style scoped>
.occ { display: grid; gap: 8px; padding: 10px; border: 1px solid var(--border-strong); border-radius: 6px;
  background: var(--surface); text-align: left; font-size: 12px; }
.occ__lead { margin: 0; color: var(--text-2); }
.occ__facts { border-left: 3px solid var(--border); padding-left: 8px; color: var(--text-2); }
.occ__facts-heading { font-weight: 600; }
.occ__facts ul { margin: 4px 0 0; padding-left: 16px; }
.occ__row { display: grid; grid-template-columns: 90px 1fr; gap: 8px; align-items: center; }
.occ__row--wide { align-items: start; }
.occ__value, .occ__justification { padding: 6px; border: 1px solid var(--border-strong); border-radius: 5px;
  font: inherit; background: var(--surface); }
.occ__error { margin: 0; color: var(--danger-strong); }
.occ__actions { display: flex; gap: 8px; justify-content: flex-end; }
.occ__actions button { padding: 6px 10px; border-radius: 5px; border: 1px solid var(--border-strong);
  background: var(--surface); font: inherit; cursor: pointer; }
.occ__save { border-color: var(--accent-strong); color: var(--accent-strong); font-weight: 600; }
.occ__save:disabled { opacity: 0.5; cursor: not-allowed; }
</style>
