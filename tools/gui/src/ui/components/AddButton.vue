<script setup lang="ts">
/**
 * "+ Add …": the dashed button under an editor's list that adds one more to it — a parameter, a binding, a
 * condition, a style rule. It keeps its own distance from the list, or the note an empty list shows, above it,
 * and from the next section below, so no editor spaces it by hand. Several stand in a row with the row's gap.
 */
</script>

<template>
  <button
    type="button"
    class="add-btn"
  >
    <slot />
  </button>
</template>

<style scoped>
.add-btn {
  appearance: none; border: 1px dashed var(--border-strong); background: var(--surface); color: var(--muted);
  border-radius: 7px; padding: 5px 10px; font-size: 12px; font-weight: 600; cursor: pointer;
  margin-block: 8px;
}
.add-btn:hover { border-color: var(--indigo); color: var(--indigo-text); }
</style>
