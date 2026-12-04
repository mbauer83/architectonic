<script setup lang="ts">
/**
 * The switch a graph exploration carries for the relations between neighbours: off by default, so what
 * is drawn is what was explored and how it is related. One control for both explorers; what it
 * switches, and where its position is kept, is `useNeighbourRelations`.
 */
defineProps<{ shown: boolean }>()
defineEmits<{ show: [shown: boolean] }>()
</script>

<template>
  <label
    class="neighbour-toggle"
    title="Also draw the relations between neighbours, not only those of what was explored"
  >
    <input
      type="checkbox"
      :checked="shown"
      data-testid="neighbour-relations-toggle"
      @change="$emit('show', ($event.target as HTMLInputElement).checked)"
    >
    Relations between neighbours
  </label>
</template>

<style scoped>
.neighbour-toggle {
  display: inline-flex; align-items: center; gap: 4px; font-size: 11px; color: var(--text-2);
  cursor: pointer; white-space: nowrap;
}
</style>
