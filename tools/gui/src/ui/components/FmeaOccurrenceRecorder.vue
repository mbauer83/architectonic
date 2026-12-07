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
 * What the model knows about the element is shown as rows, one per kind of fact, each a sentence with a
 * count and a tick box, **none ticked**; the instances behind them are behind a disclosure. The
 * judgement rests on the rows its author ticks and stops applying when one of their statements
 * changes. The **value and the rationale are never pre-filled**: pre-filling a rank would make the
 * judgement the tool's, and seeding the rationale with the facts made every justification the same
 * boilerplate.
 *
 * The rows and instances are the failure mode's own factor read (`GET /api/assurance/nodes/{id}/factors`),
 * which states the rows whole and the instances a page at a time.
 */
import { computed, onMounted, ref } from 'vue'
import {
  evidencePages,
  factorRequestBody,
  initialDraft,
  isSubmittable,
  recorderErrorMessage,
} from './FmeaOccurrenceRecorder.helpers'
import type { FailureModeView } from '../views/AssuranceFmeaView.helpers'
import type { FmeaEvidenceRow } from '../../domain/schemas/assurance-fmea'

const props = defineProps<{
  failureMode: FailureModeView
  scale: readonly string[]
}>()

const emit = defineEmits<{ recorded: []; cancelled: [] }>()

// Who made the judgement is not asked for: the server records it, so no client can attribute a
// judgement to someone else.
/** The rows an author may tick, and the instances behind them; read on open. */
const rows = ref<readonly FmeaEvidenceRow[]>([])
const instances = ref<string[]>([])
const draft = ref(initialDraft())
const error = ref('')
const saving = ref(false)

onMounted(async () => {
  const address = apiUrl(`/api/assurance/nodes/${encodeURIComponent(props.failureMode.node_id)}/factors`)
  // Every page of instances: a hub's run to hundreds. The rows are whole on every page.
  const walked = await walkPagesBy(address, evidencePages((stated) => { rows.value = stated })).catch(() => null)
  if (!walked?.ok) return
  instances.value = walked.items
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
      body: JSON.stringify(factorRequestBody(rows.value, draft.value)),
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

    <fieldset
      v-if="rows.length"
      class="occ__facts"
    >
      <legend class="occ__facts-heading">
        What the model knows — tick what your judgement rests on, if anything
      </legend>
      <label
        v-for="row in rows"
        :key="row.kind"
        class="occ__fact"
      >
        <input
          v-model="draft.ticked"
          type="checkbox"
          :value="row.kind"
        >
        <span>{{ row.statement }}</span>
      </label>
      <details v-if="instances.length">
        <summary>Every instance ({{ instances.length }})</summary>
        <ul>
          <li
            v-for="(instance, index) in instances"
            :key="index"
          >
            {{ instance }}
          </li>
        </ul>
      </details>
    </fieldset>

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
.occ__facts { border: 0; border-left: 3px solid var(--border); margin: 0; padding: 0 0 0 8px; color: var(--text-2);
  display: grid; gap: 4px; }
.occ__fact { display: flex; gap: 6px; align-items: baseline; }
.occ__facts-heading { font-weight: 600; }
.occ__facts ul { margin: 4px 0 0; padding-left: 16px; max-height: 12em; overflow: auto; }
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
