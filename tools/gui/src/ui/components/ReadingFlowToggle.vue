<script setup lang="ts">
/**
 * The flow toggle of a reading. It latches: on stays on across selections until it is pressed again.
 * Under reduced motion it is unavailable and says why.
 *
 * One control for every surface that offers a reading, as `ReadingReachControl` is.
 */
defineProps<{ flowOn: boolean; reducedMotion: boolean }>()
const emit = defineEmits<{ 'toggle-flow': [] }>()

const FLOW_TITLE = 'Animate the direction of flow along the reading; stays on until switched off'
</script>

<template>
  <div class="row">
    <span class="lbl">Flow</span>
    <button
      type="button"
      class="flow-toggle"
      data-testid="reader-flow"
      :aria-pressed="flowOn && !reducedMotion"
      :aria-disabled="reducedMotion || undefined"
      :title="reducedMotion ? 'Reduced motion is on' : FLOW_TITLE"
      @click="emit('toggle-flow')"
    >
      {{ flowOn && !reducedMotion ? '■ Animating' : '▶ Animate' }}
    </button>
  </div>
  <p
    v-if="reducedMotion"
    class="note"
  >
    Off: this browser asks for reduced motion. The arrowheads carry the direction.
  </p>
</template>

<style scoped src="./ReadingControls.css"></style>
