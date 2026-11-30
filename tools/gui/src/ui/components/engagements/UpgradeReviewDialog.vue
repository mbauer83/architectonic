<script setup lang="ts">
/**
 * Reviewing the upgrade of an engagement attached read-only: each step the product would run, worked out
 * on a copy, with the change to each file. Nothing is written until *Accept*, which applies the steps as
 * one commit and publishes it as the deployment's push setting allows; *Reject* keeps the engagement
 * attached read-only. Either is the review's: if the repository moved since, the server refuses.
 *
 * An engagement waiting for its upgrade, not served at all until it is accepted, is offered no *Reject*.
 */
import { onMounted, ref } from 'vue'
import { AccessRefused } from '../../../adapters/http/accessClient'
import { decideUpgrade, reviewUpgrade } from '../../../adapters/http/engagementsClient'
import type { UpgradeDecisionMade, UpgradeReview } from '../../../domain/schemas/engagements'
import ConfirmDialog from '../ConfirmDialog.vue'

const props = withDefaults(defineProps<{ name: string, rejectable?: boolean }>(), { rejectable: true })
const emit = defineEmits<{ decided: [message: string], cancel: [] }>()

const review = ref<UpgradeReview | null>(null)
const failure = ref<string | null>(null)
const busy = ref(false)
const said = (error: unknown): string => (error instanceof AccessRefused ? error.message : 'The server could not be reached.')

onMounted(async () => {
  try {
    review.value = await reviewUpgrade(props.name)
  } catch (error) {
    failure.value = said(error)
  }
})

/** What a decision came to, in one line. */
const outcome = (made: UpgradeDecisionMade): string => {
  if (made.decision === 'reject') return `${props.name} stays attached read-only.`
  const published: Record<NonNullable<UpgradeDecisionMade['published']>, string> = {
    pushed: 'upgraded and pushed',
    branch: `upgraded on the branch ${made.branch ?? ''}; it stays read-only until that is merged and pulled`,
    local: 'upgraded in its repository on this server',
    nothing: 'left as it was: there was nothing to upgrade',
  }
  return `${props.name} is ${published[made.published ?? 'nothing']}.`
}

const decide = async (decision: 'accept' | 'reject'): Promise<void> => {
  if (review.value === null) return
  busy.value = true
  try {
    emit('decided', outcome(await decideUpgrade(props.name, decision, review.value.digest)))
  } catch (error) {
    failure.value = said(error)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <ConfirmDialog
    :title="`Upgrade ${name}?`"
    confirm-label="Accept"
    :blocked="review === null"
    :busy="busy"
    @cancel="emit('cancel')"
    @confirm="decide('accept')"
  >
    <p
      v-if="failure"
      class="field-error"
      role="alert"
    >
      {{ failure }}
    </p>
    <template v-if="review">
      <p data-testid="upgrade-review">
        From format {{ review.from_format ?? 'unrecorded' }} to {{ review.to_format }}, in
        {{ review.steps.length }} {{ review.steps.length === 1 ? 'step' : 'steps' }}, as one commit.
      </p>
      <details
        v-for="step in review.steps"
        :key="step.step_id"
        class="step"
      >
        <summary>{{ step.description }} <span class="muted">· {{ step.files.length }} files</span></summary>
        <div
          v-for="file in step.files"
          :key="file.path"
        >
          <code>{{ file.path }}</code>
          <pre class="step__diff">{{ file.diff }}</pre>
        </div>
      </details>
      <button
        v-if="rejectable"
        type="button"
        class="btn btn--small"
        :disabled="busy"
        @click="decide('reject')"
      >
        Reject; keep it read-only
      </button>
    </template>
  </ConfirmDialog>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.step summary { cursor: pointer; font-size: 13px; }
.step__diff {
  font-size: 11px; max-height: 220px; overflow: auto; margin: 4px 0 8px; background: var(--code-bg);
  color: var(--code-text); padding: 8px; border-radius: 4px;
}
</style>
