<script setup lang="ts">
/**
 * Every activation of the policy text, newest first. One can be compared with the text in force, line by
 * line, and *Use this text* loads it into the editor for a new preview — never straight back into force.
 */
import { computed, onMounted, ref } from 'vue'
import { AccessRefused } from '../../../adapters/http/accessClient'
import { listPolicyActivations, readPolicyActivation } from '../../../adapters/http/policyClient'
import type { PolicyActivation, PolicyActivationText } from '../../../domain/schemas/accessAdministration'
import type { NameOf } from '../../../domain/identityChangeRecords'
import { lineDiff } from '../../../domain/lineDiff'
import { shownWhen } from '../../../domain/posixTime'

const props = defineProps<{ inForce: string, nameOf: NameOf }>()
const emit = defineEmits<{ use: [text: string] }>()

const activations = ref<readonly PolicyActivation[]>([])
const compared = ref<PolicyActivationText | null>(null)
const failure = ref<string | null>(null)
const changes = computed(() => (compared.value === null ? [] : lineDiff(compared.value.policies, props.inForce)))
const differs = computed(() => changes.value.some((change) => change.kind !== 'same'))

const said = (error: unknown): string => (error instanceof AccessRefused ? error.message : 'The server could not be reached.')
onMounted(async () => {
  try {
    activations.value = [...await listPolicyActivations()].sort((a, b) => b.at - a.at)
  } catch (error) {
    failure.value = said(error)
  }
})
const compare = async (activation: PolicyActivation): Promise<void> => {
  try {
    compared.value = await readPolicyActivation(activation.id)
  } catch (error) {
    failure.value = said(error)
  }
}
</script>

<template>
  <section data-testid="policy-history">
    <p
      v-if="failure"
      class="notice notice--danger"
      role="alert"
    >
      {{ failure }}
    </p>
    <ul class="card history">
      <li
        v-for="activation in activations"
        :key="activation.id"
      >
        <span>
          {{ shownWhen(activation.at) }} by {{ nameOf(activation.by) }}
          <span class="muted">· engine {{ activation.engine_version }} · <code>{{ activation.policy_digest.slice(0, 12) }}</code>
            <template v-if="activation.held_back > 0"> · {{ activation.held_back }} held back</template></span>
          <span
            v-if="activation.in_force"
            class="chip"
          >in force</span>
        </span>
        <button
          v-if="!activation.in_force"
          type="button"
          class="btn btn--small"
          @click="compare(activation)"
        >
          Compare
        </button>
      </li>
    </ul>
    <div
      v-if="compared"
      class="card history__diff"
      data-testid="policy-diff"
    >
      <div class="actions history__head">
        <strong>{{ shownWhen(compared.at) }} against the text in force</strong>
        <button
          type="button"
          class="btn btn--small"
          @click="emit('use', compared.policies)"
        >
          Use this text
        </button>
      </div>
      <p v-if="!differs">
        The same text.
      </p>
      <pre
        v-else
        class="history__lines"
      ><span
        v-for="(change, index) in changes"
        :key="index"
        :class="`history__line--${change.kind}`"
      >{{ change.kind === 'added' ? '+ ' : change.kind === 'removed' ? '- ' : '  ' }}{{ change.line }}
</span></pre>
    </div>
  </section>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.history { list-style: none; margin: 0; padding: 0; }
.history li {
  display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 8px 16px; font-size: 13px;
  border-bottom: 1px solid var(--hair);
}
.history li:last-child { border-bottom: 0; }
.history .chip { margin-left: 8px; }
.history__diff { margin-top: 12px; }
.history__head { justify-content: space-between; margin-bottom: 8px; }
.history__lines { margin: 0; font-size: 12px; max-height: 360px; overflow: auto; }
.history__line--added { background: var(--ok-soft); color: var(--ok-text); }
.history__line--removed { background: var(--danger-soft); color: var(--danger-strong); }
</style>
