<script setup lang="ts">
/**
 * Why an account may or may not act at one place: for each action, the roles that give it and the
 * policies that decided; for one it lacks, the reason and whom to ask.
 */
import { computed } from 'vue'
import type { AccessExplanation, Administrator, CellDecision } from '../../domain/schemas/access'
import GrantLine from './GrantLine.vue'
import { refusalWords } from '../../domain/accessGrid'

const props = defineProps<{
  heading: string
  explanation: AccessExplanation | null
  failure: string | null
}>()

const allowed = (action: 'read' | 'write'): boolean =>
  props.explanation?.decisions.some((decision) => decision.action === action && decision.permitted) ?? false
const summary = computed(() => {
  if (allowed('write')) return 'read and write'
  return allowed('read') ? 'read' : 'nothing'
})
const nameOf = (administrator: Administrator): string => administrator.display_name ?? administrator.login
const askWhom = computed(() => (props.explanation?.administered_by ?? []).map(nameOf).join(', '))
const verb = (decision: CellDecision): string => (decision.action === 'read' ? 'Reading' : 'Writing')
</script>

<template>
  <aside
    class="explanation"
    data-testid="access-explanation"
  >
    <h3>{{ heading }}: {{ explanation ? summary : '…' }}</h3>
    <p
      v-if="failure"
      role="alert"
    >
      {{ failure }}
    </p>
    <template v-if="explanation">
      <div
        v-for="decision in explanation.decisions"
        :key="decision.action"
        class="explanation__decision"
      >
        <template v-if="decision.permitted">
          <p
            v-for="grant in decision.grants"
            :key="`${grant.subject_kind}|${grant.subject_id}|${grant.role}|${grant.space}`"
          >
            <GrantLine
              :grant="grant"
              :through-group="grant.subject_kind === 'group'"
            />
          </p>
          <p v-if="decision.grants.length === 0">
            {{ verb(decision) }} is allowed by policy, not by a role.
          </p>
        </template>
        <p v-else>
          {{ verb(decision) }} is not allowed. {{ refusalWords(decision.reason) }}
          <template v-if="askWhom">
            Ask {{ askWhom }}.
          </template>
        </p>
        <p
          v-if="decision.policies.length > 0"
          class="explanation__policies"
        >
          Policies: <code>{{ decision.policies.join(', ') }}</code>
        </p>
      </div>
    </template>
  </aside>
</template>

<style scoped>
.explanation {
  flex: 1 1 320px; max-width: 420px; padding: 12px 16px; font-size: 13px; background: var(--info-soft);
  border-left: 3px solid var(--accent); border-radius: 0 6px 6px 0;
}
.explanation h3 { font-size: 14px; font-weight: 700; margin: 0 0 8px; }
.explanation p { margin: 0 0 6px; }
.explanation__decision { margin-bottom: 8px; }
.explanation__policies { color: var(--muted); }
</style>
