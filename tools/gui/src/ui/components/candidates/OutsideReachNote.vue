<script setup lang="ts">
/**
 * How many of a candidate's items its reader may not see, said as a count and never by name (B199). Nothing
 * is shown where they see all of it.
 */
import { outsideReachNote } from '../../../domain/candidates/outsideReach'

defineProps<{ count: number }>()
</script>

<template>
  <span
    v-if="count > 0"
    class="outside-reach"
    data-testid="outside-reach"
  >{{ outsideReachNote(count) }}</span>
</template>

<style scoped>
.outside-reach { font-size: 12px; color: var(--muted); }
</style>
