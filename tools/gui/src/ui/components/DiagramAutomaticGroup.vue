<script setup lang="ts">
/**
 * *Automatic:* at the start of the canvas edit bar (B200 5.1): *Arrange*, and a checkbox per box switch the
 * diagram's type declares, with short labels on the bar and the full name as each checkbox's accessible name.
 * A re-check that would replace something, or discard positions, is asked here first, with Cancel focused.
 */
import type { DiagramEditMode } from '../composables/useDiagramEditMode'
import { useCanvasSwitches } from '../composables/useCanvasSwitches'
import EditBarQuestion from './EditBarQuestion.vue'

const props = defineProps<{ edit: DiagramEditMode }>()

const group = useCanvasSwitches(props.edit)
</script>

<template>
  <EditBarQuestion
    v-if="group.question.value"
    label="Drawing automatically again"
    data-testid="automatic-question"
    @keydown.esc.stop="group.question.value = null"
  >
    <span>{{ group.question.value.text }}</span>
    <button
      type="button"
      class="btn btn-plain btn-sm"
      data-autofocus
      data-testid="automatic-question-cancel"
      @click="group.question.value = null"
    >
      Cancel <kbd>Esc</kbd>
    </button>
    <button
      type="button"
      class="btn btn-danger btn-sm"
      data-testid="automatic-question-confirm"
      @click="group.question.value.answer()"
    >
      {{ group.question.value.confirm }}
    </button>
  </EditBarQuestion>
  <span
    v-else
    class="automatic"
    role="group"
    aria-label="Automatic"
    data-testid="automatic-group"
  >
    <span class="name">Automatic:</span>
    <label title="Arrange automatically">
      <input
        type="checkbox"
        aria-label="Arrange automatically"
        :checked="!group.byHand.value"
        data-testid="automatic-arrange"
        @click.prevent="group.toggleArrange()"
      >
      Arrange
    </label>
    <label
      v-for="option in group.switches.value"
      :key="option.name"
      :title="option.label"
    >
      <input
        type="checkbox"
        :aria-label="option.label"
        :checked="group.automatic(option)"
        :data-testid="`automatic-${option.name}`"
        @click.prevent="group.toggle(option)"
      >
      {{ option.switch?.short_label }}
    </label>
  </span>
</template>

<!-- The bar's own buttons and keys, so a question asked here looks like the bar's other questions. -->
<style scoped src="./DiagramEditBar.css"></style>
<style scoped>
.automatic { display: inline-flex; align-items: center; gap: 10px; font-size: 12px; }
.automatic label { display: inline-flex; align-items: center; gap: 4px; }
.name { color: var(--muted); }
</style>
