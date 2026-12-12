<script setup lang="ts">
/**
 * Accepting a selection: first a dry run, whose answer the dialog shows — what was chosen, what is included
 * because something chosen needs it, which of them were never opened, and the verifier's verdict over `main`
 * as it is now. Where the dry run refuses, the refusal is shown instead of the accept button.
 *
 * An entity is accepted with the relations it owns. Where the selection leaves one out (`relation_split`), the
 * refusal offers the three ways on: accept the relations too, leave their owners for the rejection, or drop
 * the relations explicitly — the dry run is then asked again with them dropped, and the accept rejects them.
 */
import { computed, onMounted, ref } from 'vue'
import ConfirmDialog from './ConfirmDialog.vue'
import type { AcceptOutcome, DecidedChangeSummary, Review } from '../../domain/schemas/reviews'
import { keyOf } from '../../domain/reviewSelection'
import { type ReviewRefusal, changesCount, concernLine, refusalOf } from '../views/ReviewView.helpers'

const props = defineProps<{
  review: Review
  opened: ReadonlySet<string>
  /** What the page selected because something chosen needs it. The page sends the whole selection, so the
   *  server sees every change as chosen; which were included is the page's to say. */
  includedKeys: ReadonlySet<string>
  accept: (note: string, dryRun: boolean, dropping?: readonly string[]) => Promise<AcceptOutcome>
}>()
const emit = defineEmits<{
  done: [], cancel: [], reload: [],
  /** Accept these relations too, with what they need. */
  acceptToo: [keys: readonly string[]],
  /** Leave these relations' owners (and other ends) out, for the rejection. */
  leaveBoth: [keys: readonly string[]],
}>()

const preview = ref<AcceptOutcome | null>(null)
const refusal = ref<ReviewRefusal | null>(null)
/** The relations the reviewer chose to drop explicitly. */
const dropping = ref<readonly string[]>([])
/** The changes a `relation_split` refusal names, by the page's keys. */
const splitKeys = computed(() => refusal.value?.code !== 'relation_split' ? [] : refusal.value.concerns
  .map((concern) => props.review.changes.find((one) =>
    one.kind === concern.kind && one.artifact_id === concern.artifact_id))
  .filter((one) => one !== undefined).map(keyOf))
const note = ref('')
const busy = ref(true)
const isIncluded = (one: DecidedChangeSummary) => one.included || props.includedKeys.has(keyOf(one))
const chosen = computed(() => preview.value?.accepted.filter((one) => !isIncluded(one)) ?? [])
const included = computed(() => preview.value?.accepted.filter(isIncluded) ?? [])
const unopened = (one: DecidedChangeSummary) => !props.opened.has(keyOf(one))
const count = computed(() => preview.value?.accepted.length ?? 0)
const proposer = computed(() => props.review.engagement || props.review.branch)

const check = async (): Promise<void> => {
  busy.value = true
  refusal.value = null
  try {
    preview.value = await props.accept('', true, dropping.value)
  } catch (failure: unknown) {
    refusal.value = refusalOf(failure)
  } finally {
    busy.value = false
  }
}
onMounted(check)

const dropThem = async (): Promise<void> => {
  dropping.value = [...dropping.value, ...splitKeys.value]
  await check()
}

const confirm = async (): Promise<void> => {
  busy.value = true
  try {
    await props.accept(note.value, false, dropping.value)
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
          :key="concernLine(concern)"
        >
          {{ concernLine(concern) }}
        </li>
      </ul>
      <div
        v-if="splitKeys.length > 0"
        class="accept__split"
        data-testid="accept-relation-split"
      >
        <button
          type="button"
          class="btn"
          @click="emit('acceptToo', splitKeys)"
        >
          Accept the relations too
        </button>
        <button
          type="button"
          class="btn"
          @click="emit('leaveBoth', splitKeys)"
        >
          Leave both for the rejection
        </button>
        <button
          type="button"
          class="btn btn--danger"
          @click="dropThem"
        >
          Drop the relations
        </button>
      </div>
      <button
        v-else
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
      <template v-if="preview.dropped.length > 0">
        <h3>Dropped: rejected in the same act, and named to the proposer</h3>
        <ul data-testid="accept-dropped">
          <li
            v-for="one in preview.dropped"
            :key="one.kind + one.artifact_id"
          >
            {{ one.name }} · {{ one.kind }} {{ one.status }}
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
.accept__split { display: flex; gap: 0.5rem; flex-wrap: wrap; margin-bottom: 0.5rem; }
.accept__says { color: var(--muted); font-size: 0.85rem; }
h3 { font-size: 0.9rem; margin: 0.5rem 0 0.25rem; }
</style>
