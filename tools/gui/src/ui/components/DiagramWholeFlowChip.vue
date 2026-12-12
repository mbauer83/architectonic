<script setup lang="ts">
/**
 * Says on the canvas that the flow is shown on every relation of the diagram, and stops it (option A of the
 * whole-diagram reading). Drawn while the switch in the Reading note is on and nothing is selected: a picture
 * that moves everywhere says why, where the reader is looking.
 */
defineProps<{
  /** Drawn still rather than moving: the reader prefers reduced motion. */
  still: boolean
}>()
defineEmits<{ stop: [] }>()
</script>

<template>
  <div
    class="whole-flow-chip"
    role="status"
    data-testid="whole-flow-chip"
    @mousedown.stop
    @pointerdown.stop
  >
    <span>Flow: all relations{{ still ? ' (still)' : '' }}</span>
    <button
      type="button"
      data-testid="whole-flow-stop"
      @click="$emit('stop')"
    >
      Stop
    </button>
  </div>
</template>

<style scoped>
.whole-flow-chip {
  position: absolute; top: 10px; left: 10px; z-index: 3; display: flex; align-items: center; gap: 8px;
  padding: 4px 6px 4px 10px; border: 1px solid var(--hair); border-radius: 999px; background: var(--paper);
  font-size: 12px; color: var(--ink); box-shadow: 0 1px 2px rgb(0 0 0 / 8%);
}
.whole-flow-chip button {
  border: 1px solid var(--hair); border-radius: 999px; background: transparent; padding: 1px 8px;
  font: inherit; color: var(--accent); cursor: pointer;
}
@media print { .whole-flow-chip { display: none; } }
</style>
