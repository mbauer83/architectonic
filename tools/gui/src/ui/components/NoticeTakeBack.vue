<script setup lang="ts">
/**
 * Taking the rejected promotions of one notice back into this engagement: the button on the notice. It asks
 * first — a dry run says where each artifact would lie again and what becomes of its relations — and writes
 * only when that is confirmed. Every promotion the notice names comes back in the one act, and where that
 * leaves nothing else on the notice the notice is dismissed with it, which the answer says.
 */
import { computed, inject, ref } from 'vue'
import { Effect } from 'effect'
import { reviewRepositoryKey } from '../keys'
import type { TakeBackOutcome, TakenBackPromotion } from '../../domain/schemas/reviews'
import { counted } from '../../domain/countedNoun'
import ActionButton from './ActionButton.vue'

const props = defineProps<{ noticeId: string }>()
const emit = defineEmits<{ takenBack: [noticeDismissed: boolean] }>()

const repo = inject(reviewRepositoryKey)!
const outcome = ref<TakeBackOutcome | null>(null)
/** Which run is under way, if any: asking what taking back would do, or doing it. */
const running = ref<'asking' | 'taking' | null>(null)
const busy = computed(() => running.value !== null)
const failed = ref('')

const run = async (dryRun: boolean): Promise<void> => {
  running.value = dryRun ? 'asking' : 'taking'
  failed.value = ''
  try {
    outcome.value = await Effect.runPromise(repo.takeBackPromotions(props.noticeId, { dryRun }))
    if (outcome.value.executed) emit('takenBack', outcome.value.notice_dismissed)
  } catch (error) {
    failed.value = error instanceof Error ? error.message : String(error)
  } finally {
    running.value = null
  }
}

const proposed = computed(() => outcome.value !== null && !outcome.value.executed)
const mayConfirm = computed(() =>
  proposed.value && outcome.value!.taken_back.length > 0 && outcome.value!.verification_errors.length === 0)
/** What became of an artifact's relations, said so that none reads as lost when none was: each relation it
 *  states again is counted, and each that could not be restored is listed beneath with the reason. */
const relationsSaid = (one: TakenBackPromotion): string => {
  if (one.relations_restored.length > 0) return `${counted(one.relations_restored.length, 'relation')} restored`
  return one.not_restored.length > 0 ? 'no relation restored' : 'it owned no relations to restore'
}
const places: Record<string, string> = {
  recorded: 'where it lay', history: 'where the engagement\'s history holds it',
  enterprise_path: 'where the enterprise repository held it',
}
</script>

<template>
  <div
    class="notice-take-back"
    data-testid="notice-take-back"
  >
    <p v-if="outcome === null">
      <ActionButton
        data-testid="take-back-ask"
        :busy="running === 'asking'"
        busy-label="Checking what taking back would do…"
        @click="run(true)"
      >
        Take back into this engagement
      </ActionButton>
    </p>
    <template v-if="outcome !== null">
      <p class="notice-take-back__head">
        {{ outcome.executed ? 'Taken back into this engagement:' : 'Taking back would restore:' }}
      </p>
      <ul class="notice-take-back__list">
        <li
          v-for="one in outcome.taken_back"
          :key="one.artifact_id"
          :data-testid="`taken-back-${one.artifact_id}`"
        >
          <strong>{{ one.name }}</strong> to <code>{{ one.restored_to }}</code> ({{ places[one.origin] }})
          · {{ relationsSaid(one) }}
          <ul v-if="one.not_restored.length > 0">
            <li
              v-for="lost in one.not_restored"
              :key="lost.connection_id"
            >
              Not restored: <code>{{ lost.connection_id }}</code> — {{ lost.reason }}
            </li>
          </ul>
        </li>
        <li
          v-for="one in outcome.skipped"
          :key="one.artifact_id"
          class="notice-take-back__skipped"
        >
          <code>{{ one.artifact_id }}</code> stays as it is: {{ one.reason }}.
        </li>
      </ul>
      <ul
        v-if="outcome.verification_errors.length > 0"
        class="notice-take-back__errors"
        role="alert"
      >
        <li
          v-for="error in outcome.verification_errors"
          :key="error"
        >
          {{ error }}
        </li>
      </ul>
      <p
        v-if="outcome.notice_dismissed"
        data-testid="take-back-dismisses"
      >
        {{ outcome.executed
          ? 'Nothing else is left on this notice, so it is dismissed.'
          : 'Nothing else is left on this notice: taking back dismisses it.' }}
      </p>
      <p
        v-if="proposed"
        class="notice-take-back__actions"
      >
        <ActionButton
          variant="primary"
          data-testid="take-back-confirm"
          :busy="running === 'taking'"
          busy-label="Taking back…"
          :disabled="busy || !mayConfirm"
          @click="run(false)"
        >
          Take back
        </ActionButton>
        <ActionButton
          :disabled="busy"
          @click="outcome = null"
        >
          Cancel
        </ActionButton>
      </p>
    </template>
    <p
      v-if="failed"
      class="notice-take-back__errors"
      role="alert"
    >
      {{ failed }}
    </p>
  </div>
</template>

<style scoped>
.notice-take-back { font-size: 0.9rem; display: grid; gap: 0.2rem; }
.notice-take-back__head, .notice-take-back p { margin: 0; }
.notice-take-back__list { margin: 0; padding-left: 1.2rem; }
.notice-take-back__skipped { color: var(--muted); }
.notice-take-back__errors { color: var(--danger, var(--text)); margin: 0; }
.notice-take-back__actions { display: flex; gap: 0.5rem; flex-wrap: wrap; margin-top: 0.3rem; }
</style>
