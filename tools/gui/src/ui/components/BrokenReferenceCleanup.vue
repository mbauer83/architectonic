<script setup lang="ts">
/**
 * Cleaning up the engagement's broken references: references to an enterprise entity, document or diagram the
 * enterprise no longer holds, and the relations that name them. It asks first — a dry run names every removal
 * and every reference kept because its rejected promotion can still be taken back — and writes only when that
 * is confirmed. The backend refuses both runs while the enterprise checkout is behind its remote, and the
 * refusal is shown as it is said.
 */
import { computed, inject, ref } from 'vue'
import { Effect } from 'effect'
import { reviewRepositoryKey } from '../keys'
import type { BrokenReferenceCleanup } from '../../domain/schemas/reviews'
import { counted } from '../../domain/countedNoun'
import { useCan } from '../composables/usePermissions'
import { readErrorMessage } from '../lib/errors'
import ActionButton from './ActionButton.vue'

const repo = inject(reviewRepositoryKey)!
const may = useCan('connections_cleanup_broken_references')
const outcome = ref<BrokenReferenceCleanup | null>(null)
/** Which run is under way, if any: asking what cleaning up would remove, or removing it. */
const running = ref<'asking' | 'removing' | null>(null)
const busy = computed(() => running.value !== null)
const failed = ref('')

const run = async (dryRun: boolean): Promise<void> => {
  running.value = dryRun ? 'asking' : 'removing'
  failed.value = ''
  try {
    outcome.value = await Effect.runPromise(repo.cleanUpBrokenReferences({ dryRun }))
  } catch (error) {
    failed.value = readErrorMessage(error)
  } finally {
    running.value = null
  }
}

const broken = computed(() => counted(outcome.value?.broken_grfs.length ?? 0, 'broken reference'))
const proposed = computed(() => outcome.value !== null && !outcome.value.executed)
const heading = computed(() => {
  if (outcome.value === null) return ''
  if (outcome.value.broken_grfs.length === 0) return 'No broken references.'
  return outcome.value.executed ? `Removed ${broken.value}:` : `Cleaning up would remove ${broken.value}:`
})
</script>

<template>
  <section
    class="reference-cleanup"
    aria-label="Broken references"
    data-testid="reference-cleanup"
  >
    <p class="reference-cleanup__lead">
      References to what the enterprise no longer holds, and the relations naming them.
      <ActionButton
        v-if="!proposed"
        small
        data-testid="cleanup-ask"
        :busy="running === 'asking'"
        busy-label="Checking…"
        :disabled="!may.allowed"
        :title="may.allowed ? undefined : may.reason"
        @click="run(true)"
      >
        Check for broken references…
      </ActionButton>
    </p>
    <template v-if="outcome !== null">
      <p class="reference-cleanup__head">
        {{ heading }}
      </p>
      <ul
        v-if="outcome.actions.length > 0"
        class="reference-cleanup__list"
      >
        <li
          v-for="action in outcome.actions"
          :key="`${action.action}:${action.path}:${action.detail}`"
        >
          {{ action.detail ?? action.path }}
        </li>
      </ul>
      <ul
        v-if="outcome.awaiting_take_back.length > 0"
        class="reference-cleanup__list reference-cleanup__kept"
      >
        <li
          v-for="kept in outcome.awaiting_take_back"
          :key="kept.reference_id"
        >
          <code>{{ kept.reference_id }}</code> is kept: its rejected promotion can still be taken back.
        </li>
      </ul>
      <ul
        v-if="outcome.errors.length > 0"
        class="reference-cleanup__errors"
        role="alert"
      >
        <li
          v-for="error in outcome.errors"
          :key="error"
        >
          {{ error }}
        </li>
      </ul>
      <p
        v-if="proposed"
        class="reference-cleanup__actions"
      >
        <ActionButton
          v-if="outcome.broken_grfs.length > 0"
          variant="danger"
          data-testid="cleanup-confirm"
          :busy="running === 'removing'"
          busy-label="Removing…"
          :disabled="busy || !may.allowed"
          @click="run(false)"
        >
          Remove {{ broken }}
        </ActionButton>
        <ActionButton
          :disabled="busy"
          @click="outcome = null"
        >
          {{ outcome.broken_grfs.length > 0 ? 'Cancel' : 'Close' }}
        </ActionButton>
      </p>
    </template>
    <p
      v-if="failed"
      class="reference-cleanup__errors"
      role="alert"
    >
      {{ failed }}
    </p>
  </section>
</template>

<style scoped>
.reference-cleanup { font-size: 0.9rem; display: grid; gap: 0.2rem; margin: 0.75rem 0; }
.reference-cleanup p { margin: 0; }
.reference-cleanup__lead { color: var(--muted); }
.reference-cleanup__lead .btn { margin-left: 0.5rem; }
.reference-cleanup__actions { display: flex; gap: 0.5rem; flex-wrap: wrap; margin-top: 0.3rem; }
.reference-cleanup__list { margin: 0; padding-left: 1.2rem; }
.reference-cleanup__kept { color: var(--muted); }
.reference-cleanup__errors { color: var(--danger, var(--text)); margin: 0; }
</style>
