<script setup lang="ts">
/**
 * Rejecting what is left open on a review: always the whole remainder, including the changes `main` moved
 * under, with a reason the proposing engagement is shown. The button stays disabled until the reason holds
 * text; an error is tied to the field.
 */
import { computed, ref } from 'vue'
import ConfirmDialog from './ConfirmDialog.vue'
import type { Review } from '../../domain/schemas/reviews'
import { changesCount, refusalOf } from '../views/ReviewView.helpers'

const props = defineProps<{ review: Review, reject: (reason: string) => Promise<void> }>()
const emit = defineEmits<{ done: [], cancel: [] }>()

const reason = ref('')
const busy = ref(false)
const error = ref<string | null>(null)
const remainder = computed(() => props.review.changes
  .filter((change) => change.standing === 'open' || change.standing === 'moved_upstream'))
const proposer = computed(() => props.review.engagement || 'the proposing engagement')

const confirm = async (): Promise<void> => {
  busy.value = true
  error.value = null
  try {
    await props.reject(reason.value)
    emit('done')
  } catch (failure: unknown) {
    error.value = refusalOf(failure).message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <ConfirmDialog
    :title="`Reject the ${remainder.length} open`"
    :confirm-label="`Reject ${changesCount(remainder.length)}`"
    destructive
    :blocked="reason.trim() === ''"
    :busy="busy"
    @confirm="confirm"
    @cancel="emit('cancel')"
  >
    <p>{{ remainder.map((change) => change.name).join(' · ') }}</p>
    <label class="reject__reason">
      Reason ({{ proposer }} sees this)
      <textarea
        v-model="reason"
        rows="3"
        required
        aria-required="true"
        :aria-invalid="error !== null"
        aria-describedby="reject-reason-error"
        data-testid="reject-reason"
      />
    </label>
    <p
      id="reject-reason-error"
      role="alert"
      class="reject__error"
    >
      {{ error ?? '' }}
    </p>
    <p class="reject__kept">
      The reason is kept on the decision record and shown to the proposing engagement until they dismiss it or
      it expires.
    </p>
  </ConfirmDialog>
</template>

<style scoped>
.reject__reason { display: grid; gap: 0.25rem; }
.reject__error { color: var(--warn-text); min-height: 1em; margin: 0; }
.reject__kept { color: var(--muted); font-size: 0.85rem; }
</style>
