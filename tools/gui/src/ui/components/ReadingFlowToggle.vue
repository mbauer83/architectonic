<script setup lang="ts">
/**
 * The flow toggle of a reading. It latches: on stays on across selections until it is pressed again.
 * Under reduced motion the preference stays latched and any emphasis is still.
 *
 * One control for every surface that offers a reading, as `ReadingReachControl` is.
 */
import { computed } from 'vue'

const props = defineProps<{ flowOn: boolean; reducedMotion: boolean }>()
const emit = defineEmits<{ 'toggle-flow': [] }>()

const FLOW_TITLE = 'Animate the direction of flow along the reading; stays on until switched off'
const label = computed(() => {
  if (props.reducedMotion) return props.flowOn ? 'Flow on (still)' : 'Flow off'
  return props.flowOn ? '■ Animating' : '▶ Animate'
})
</script>

<template>
  <div class="row">
    <span class="lbl">Flow</span>
    <button
      type="button"
      class="flow-toggle"
      data-testid="reader-flow"
      :aria-pressed="flowOn"
      :aria-disabled="reducedMotion || undefined"
      :title="reducedMotion ? 'Reduced motion is on' : FLOW_TITLE"
      @click="!reducedMotion && emit('toggle-flow')"
    >
      {{ label }}
    </button>
  </div>
  <p
    v-if="reducedMotion"
    class="note"
  >
    Reduced motion is on. {{ flowOn ? 'Flow is shown with still emphasis.' : 'The arrowheads carry the direction.' }}
  </p>
</template>

<style scoped src="./ReadingControls.css"></style>
