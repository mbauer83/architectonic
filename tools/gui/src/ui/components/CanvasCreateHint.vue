<script setup lang="ts">
/**
 * The line a canvas in edit mode shows in its top-left corner saying how to add to it: right-click, and whichever
 * other openers the canvas answers. One component, so every canvas that creates says so in the same place and the
 * same words. Words, not a control: a press on it is a press on the picture beneath.
 */
import { computed } from 'vue'
import { type CreateWays, createHintText } from '../lib/canvasCreateHint'

const props = defineProps<{ ways: CreateWays }>()
const text = computed(() => createHintText(props.ways))
</script>

<template>
  <p
    class="create-hint"
    data-testid="canvas-create-hint"
  >
    {{ text }}
  </p>
</template>

<style scoped>
.create-hint {
  position: absolute; top: 8px; left: 8px; z-index: 3; margin: 0; max-width: calc(100% - 60px);
  font-size: 11px; color: var(--muted); background: var(--overlay); padding: 2px 8px; border-radius: 4px;
  pointer-events: none;
}
</style>
