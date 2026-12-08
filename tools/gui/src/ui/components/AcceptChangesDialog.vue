<script setup lang="ts">
/**
 * Accepting a selection: first a dry run, whose answer the dialog shows — what was chosen, what is included
 * because something chosen needs it, which of them were never opened, and the verifier's verdict over `main`
 * as it is now. Where the dry run refuses, the refusal is shown instead of the accept button.
 */
import { computed, onMounted, ref } from 'vue'
import ConfirmDialog from './ConfirmDialog.vue'
import type { AcceptOutcome, Review } from '../../domain/schemas/reviews'
import { changesCount, refusalOf } from '../views/ReviewView.helpers'

const props = defineProps<{
  review: Review
  opened: ReadonlySet<string>
  accept: (note: string, dryRun: boolean) => Promise<AcceptOutcome>
}>()
const emit = defineEmits<{ done: [], cancel: [], reload: [] }>()

const preview = ref<AcceptOutcome | null>(null)
const refusal = ref<{ message: string; concerns: readonly string[] } | null>(null)
const note = ref('')
const busy = ref(true)
const chosen = computed(() => preview.value?.accepted.filter((one) => !one.included) ?? [])
const included = computed(() => preview.value?.accepted.filter((one) => one.included) ?? [])
const unopened = (one: { kind: string; artifact_id: string }) => !props.opened.has(`${one.kind}\u0000${one.artifact_id}`)
const count = computed(() => preview.value?.accepted.length ?? 0)
const proposer = computed(() => props.review.engagement || props.review.branch)

onMounted(async () => {
  try {
    preview.value = await props.accept('', true)
  } catch (failure: unknown) {
    refusal.value = refusalOf(failure)
  } finally {
    busy.value = false
  }
})

const confirm = async (): Promise<void> => {
  busy.value = true
  try {
    await props.accept(note.value, false)
    emit('done')
  } catch (failure: unknown) {
    refusal.value = refusalOf(failure)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <ConfirmDialog
    :title="`Accept ${count ? changesCount(count) : 'changes'} into the enterprise repository`"
    :confirm-label="`Accept ${changesCount(count)}`"
    :blocked="refusal !== null || preview === null"
    :busy="busy"
    @confirm="confirm"
    @cancel="emit('cancel')"
  >
    <p v-if="busy && preview === null">
      Checking the selection against main…
    </p>
    <div
      v-if="refusal"
      role="alert"
      class="accept__refusal"
    >
      <p>{{ refusal.message }}</p>
      <ul v-if="refusal.concerns.length > 0">
        <li
          v-for="concern in refusal.concerns"
          :key="concern"
        >
          {{ concern }}
        </li>
      </ul>
      <button
        type="button"
        class="btn"
        @click="emit('reload')"
      >
        Reload
      </button>
    </div>
    <template v-if="preview && !refusal">
      <h3>You chose</h3>
      <ul>
        <li
          v-for="one in chosen"
          :key="one.kind + one.artifact_id"
        >
          {{ one.name }} · {{ one.kind }} {{ one.status }}<em v-if="unopened(one)"> · not yet opened</em>
        </li>
      </ul>
      <template v-if="included.length > 0">
        <h3>Included because something you chose needs them</h3>
        <ul>
          <li
            v-for="one in included"
            :key="one.kind + one.artifact_id"
          >
            {{ one.name }} · {{ one.kind }} {{ one.status }}<em v-if="unopened(one)"> · not yet opened</em>
          </li>
        </ul>
      </template>
      <p>Checked against main as it is now ({{ preview.main.slice(0, 7) }}): the repository verifies.</p>
      <label class="accept__note">
        Note for the commit (optional)
        <textarea
          v-model="note"
          rows="2"
        />
      </label>
      <p class="accept__says">
        Commits to main as “Accept {{ count }} of {{ changesCount(review.changes.length) }} proposed by {{ proposer }}”,
        naming you as the one who accepted.
      </p>
    </template>
  </ConfirmDialog>
</template>

<style scoped>
.accept__refusal { color: var(--danger-text, var(--warn-text)); }
.accept__note { display: grid; gap: 0.25rem; }
.accept__says { color: var(--muted); font-size: 0.85rem; }
h3 { font-size: 0.9rem; margin: 0.5rem 0 0.25rem; }
</style>
