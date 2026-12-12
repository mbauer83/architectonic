<script setup lang="ts">
/**
 * The flow toggle of a reading. It latches: on stays on across selections until it is pressed again.
 * Not offered under reduced motion (`useReading`), so it never has to say it is unavailable.
 *
 * One control for every surface that offers a reading, as `ReadingReachControl` is.
 */
import { computed } from 'vue'

const props = defineProps<{ flowOn: boolean }>()
const emit = defineEmits<{ 'toggle-flow': [] }>()

const FLOW_TITLE = 'Animate the direction of flow along the reading; stays on until switched off'
const label = computed(() => (props.flowOn ? '■ Animating' : '▶ Animate'))
</script>

<template>
  <div class="row">
    <span class="lbl">Flow</span>
    <button
      type="button"
      class="flow-toggle"
      data-testid="reader-flow"
      :aria-pressed="flowOn"
      :title="FLOW_TITLE"
      @click="emit('toggle-flow')"
    >
      {{ label }}
    </button>
  </div>
</template>

<style scoped src="./ReadingControls.css"></style>
