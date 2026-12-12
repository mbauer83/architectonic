<script setup lang="ts">
/**
 * The mark a relationship carries where the ontology derives it rather than holding it directly: a
 * derived relationship stands for a chain of direct ones with the elements in between left out.
 *
 * One mark for every place a relationship is listed or selected, in the chip language of the Reading
 * panel's certainty chips and deliberately quieter than they are — a stored derived relationship is
 * right as it stands.
 */
defineProps<{ title?: string }>()
</script>

<template>
  <span
    class="derived-mark"
    data-testid="derived-mark"
    :title="title ?? 'A derived relationship: it stands for a chain of direct relationships'"
  >derived</span>
</template>

<style scoped>
.derived-mark {
  flex-shrink: 0; font-size: 10px; padding: 1px 6px; border-radius: 3px; font-weight: 500; white-space: nowrap;
  border: 1px dashed var(--border-strong); background: var(--surface); color: var(--muted); }
</style>
