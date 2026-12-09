<script setup lang="ts">
/**
 * At the start of the canvas edit bar (B200 5.1): *Arrange automatically*, and for each box switch the diagram's
 * type declares a choice between its two states, in the declaration's words — "Layer boxes: automatic | own" —
 * with its hint as the tooltip. Two states and not a checkbox: choosing own hands the boxes drawn over to the
 * diagram and takes nothing off the picture. A change that would replace something, or discard positions, is
 * asked here first, with Cancel focused.
 */
import type { DiagramEditMode } from '../composables/useDiagramEditMode'
import { useCanvasSwitches } from '../composables/useCanvasSwitches'
import EditBarQuestion from './EditBarQuestion.vue'
import type { RenderingOption } from '../../domain/schemas/diagramStructure'

const props = defineProps<{ edit: DiagramEditMode }>()

const group = useCanvasSwitches(props.edit)

/** The two states of a switch, the automatic one first, each with the declaration's word for it. */
const statesOf = (option: RenderingOption) => (option.switch ? [option.switch.on, option.switch.off] : [])
  .map((value) => ({ value, label: option.values.find((one) => one.value === value)?.label ?? value }))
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
    <label>
      <input
        type="checkbox"
        aria-label="Arrange automatically"
        :checked="!group.byHand.value"
        data-testid="automatic-arrange"
        @click.prevent="group.toggleArrange()"
      >
      Arrange automatically
    </label>
    <span
      v-for="option in group.switches.value"
      :key="option.name"
      class="states"
      role="radiogroup"
      :aria-label="option.label"
      :title="option.switch?.hint"
      :data-testid="`box-switch-${option.name}`"
    >
      <span class="name">{{ option.label }}:</span>
      <label
        v-for="state in statesOf(option)"
        :key="state.value"
      >
        <input
          type="radio"
          :name="`box-switch-${option.name}`"
          :checked="group.valueOf(option) === state.value"
          :data-testid="`box-switch-${option.name}-${state.value}`"
          @click.prevent="group.choose(option, state.value)"
        >
        {{ state.label }}
      </label>
    </span>
  </span>
</template>

<!-- The bar's own buttons and keys, so a question asked here looks like the bar's other questions. -->
<style scoped src="./DiagramEditBar.css"></style>
<style scoped>
.automatic { display: inline-flex; align-items: center; gap: 10px; font-size: 12px; }
.automatic label, .states { display: inline-flex; align-items: center; gap: 4px; }
.name { color: var(--muted); }
</style>
