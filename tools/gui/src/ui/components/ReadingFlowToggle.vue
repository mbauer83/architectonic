<script setup lang="ts">
/**
 * The flow toggle of a reading. It latches: on stays on across selections until it is pressed again.
 * Not offered under reduced motion (`useReading`), so it never has to say it is unavailable.
 *
 * One control for every surface that offers a reading, as `ReadingReachControl` is.
 */
import { computed } from 'vue'
import { FLOW_WORDS } from '../lib/readingWords'

const props = defineProps<{ flowOn: boolean }>()
const emit = defineEmits<{ 'toggle-flow': [] }>()

const label = computed(() => (props.flowOn ? FLOW_WORDS.on : FLOW_WORDS.off))
</script>

<template>
  <div class="row">
    <span class="lbl">{{ FLOW_WORDS.label }}</span>
    <button
      type="button"
      class="flow-toggle"
      data-testid="reader-flow"
      :aria-pressed="flowOn"
      :title="FLOW_WORDS.title"
      @click="emit('toggle-flow')"
    >
      {{ label }}
    </button>
  </div>
</template>

<style scoped src="./ReadingControls.css"></style>
