<script setup lang="ts">
/**
 * The open advice on what a promotion would carry. Shown in the dry run so the promotion is made
 * knowingly, and never blocking: advice is a heuristic that may be a deliberate choice, which is why it
 * sits apart from the schema errors that do stop a promotion.
 *
 * Listed as an element's page lists its own (`AdviceKindList`): one line per kind, opening to its items in
 * words. A promotion carries several elements, so each item first names the element it is about, linked to
 * its page, where the advice can be accepted.
 */

import type { AdviceFinding, AdviceKindReading } from '../../domain/schemas/entities'
import { entityDetailRoute } from '../router/artifactRoutes'
import AdviceKindList from './AdviceKindList.vue'

defineProps<{ advice: readonly AdviceFinding[]; kinds: readonly AdviceKindReading[] }>()
</script>

<template>
  <div
    v-if="advice.length"
    class="advice-box"
    data-testid="promotion-advice"
  >
    <h3 class="section-title">
      Advice on what is promoted
    </h3>
    <p class="advice-note">
      Modelling heuristics that may be deliberate. They do not block the promotion; accept one on the
      element's page, with a reason, to quiet it.
    </p>
    <AdviceKindList
      :kinds="kinds"
      :open="advice"
    >
      <template #item="{ finding }">
        <RouterLink
          :to="{ path: entityDetailRoute(finding.details.artifact_id) }"
          class="advice-subject"
          data-testid="advice-subject"
        >
          {{ finding.details.name }}
        </RouterLink>
      </template>
    </AdviceKindList>
  </div>
</template>

<style scoped>
.advice-box { border: 1px solid var(--border); border-radius: 6px; padding: 10px 14px; margin-bottom: 14px; }
.section-title {
  font-size: 12px; font-weight: 700; text-transform: uppercase; letter-spacing: .05em;
  color: var(--text-2); margin-bottom: 8px;
}
.advice-note { font-size: 12px; color: var(--muted); margin: 0 0 8px; }
.advice-subject { color: var(--accent-strong); margin-right: 8px; }
</style>
