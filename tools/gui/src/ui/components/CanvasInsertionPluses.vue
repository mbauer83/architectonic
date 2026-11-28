<script setup lang="ts">
/**
 * The "+"s a structure canvas shows at its insertion points (CC-B5, AC-10): the one nearest the pointer, every one
 * that takes a dragged kind, and the one `Tab` has reached — outlined, so the keyboard's place is seen; `Enter` there
 * opens the menu as a click does. Clicking one opens the menu at that point. Names no type.
 */
import type { InsertionPoint } from '../../domain/canvasPicture'

defineProps<{
  points: readonly InsertionPoint[]
  /** The point a Shapes drag would drop on now. */
  target: string | null
  /** The point the keyboard focus is on. */
  reached: string | null
  placed: (x: number, y: number) => { left: string; top: string }
}>()
const emit = defineEmits<{ open: [event: MouseEvent, point: InsertionPoint] }>()
</script>

<template>
  <button
    v-for="point in points"
    :key="point.id"
    type="button"
    class="plus"
    :class="{ target: target === point.id, reached: reached === point.id }"
    :style="placed(point.x, point.y)"
    :aria-label="`Add: ${point.heading}`"
    data-testid="insertion-plus"
    :data-point="point.id"
    :data-reached="reached === point.id || undefined"
    @click.stop="emit('open', $event, point)"
  >
    +
  </button>
</template>

<style scoped>
.plus { position: absolute; width: 18px; height: 18px; margin: -9px 0 0 -9px; padding: 0; border: none;
  border-radius: 50%; background: var(--accent, #2563eb); color: #fff; font: 700 14px/18px sans-serif;
  cursor: pointer; box-shadow: 0 1px 3px rgba(0, 0, 0, .3); }
.plus.target { outline: 2px dashed var(--ok, #16a34a); outline-offset: 3px; }
.plus.reached { outline: 2px solid var(--accent, #2563eb); outline-offset: 3px; }
</style>
