<script setup lang="ts">
import type { Engagement } from '../../../domain/schemas/engagements'
import { shownDay } from '../../../domain/posixTime'

defineProps<{ awaiting: NonNullable<Engagement['awaiting_merge']>, busy: boolean }>()
const emit = defineEmits<{ check: [] }>()
</script>

<template>
  <div
    class="notice notice--warn awaiting-merge"
    data-testid="awaiting-merge"
  >
    <span><strong>Read-only:</strong> its upgrade waits on branch <code>{{ awaiting.branch }}</code> upstream;
      showing commit <code :title="awaiting.commit">{{ awaiting.commit.slice(0, 7) }}</code>
      since {{ shownDay(awaiting.since) }}.</span>
    <button
      type="button"
      class="btn btn--small"
      :disabled="busy"
      @click="emit('check')"
    >
      Check again
    </button>
  </div>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.awaiting-merge {
  display: flex; flex-wrap: wrap; align-items: center; gap: 6px 12px; flex-basis: 100%; margin: 4px 0 0;
}
.awaiting-merge code { overflow-wrap: anywhere; }
</style>
