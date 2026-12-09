<script setup lang="ts">
/**
 * How the diagram is drawn: one choice per rendering option its type declares, built from the declaration.
 *
 * An option declared as a switch (`switch`: drawn automatically or the diagram's own) is a choice between its
 * two states in the *Automatic* group — "Layer boxes: automatic | own", in the declaration's words, with its
 * hint beneath — beside *Arrange automatically*, which is the diagram's arrangement rather than an option: a
 * form shows its state and why it is not changed here (`arrange`). Two states and not a checkbox, because the
 * diagram's own boxes are still drawn. Every other option is a choice under *Drawing*. Nothing here names an
 * option.
 */
import { computed } from 'vue'
import type { RenderingOption } from '../../domain/schemas/diagramStructure'

const props = defineProps<{
  options: readonly RenderingOption[]
  valueOf: (option: RenderingOption) => string
  /** Whether the diagram is arranged automatically, and why the form does not change that; a new one by default. */
  arrange?: { readonly automatic: boolean; readonly reason: string }
}>()
const arranged = computed(() => props.arrange ?? {
  automatic: true, reason: 'A new diagram is arranged automatically. Arrange it on its canvas once it is created.',
})
const emit = defineEmits<{ choose: [name: string, value: string] }>()

const choices = computed(() => props.options.filter((option) => !option.switch))
const labelOf = (option: RenderingOption, value: string): string =>
  option.values.find((one) => one.value === value)?.label ?? value
const switches = computed(() => props.options.flatMap((option) => (option.switch ? [{
  option,
  hint: option.switch.hint,
  states: [option.switch.on, option.switch.off].map((value) => ({ value, label: labelOf(option, value) })),
}] : [])))
</script>

<template>
  <div class="drawing-options">
    <section
      v-if="switches.length"
      class="rendering-options"
      data-testid="diagram-automatic-options"
    >
      <h4>Automatic</h4>
      <label
        class="option"
        :title="arranged.reason"
      >
        <input
          type="checkbox"
          :checked="arranged.automatic"
          disabled
          data-testid="automatic-arrange"
        >
        <span>Arrange automatically</span>
      </label>
      <div
        v-for="one in switches"
        :key="one.option.name"
        class="option states"
        role="radiogroup"
        :aria-label="one.option.label"
        :title="one.option.description"
        :data-testid="`rendering-option-${one.option.name}`"
      >
        <span class="label">{{ one.option.label }}</span>
        <label
          v-for="state in one.states"
          :key="state.value"
        >
          <input
            type="radio"
            :name="`rendering-option-${one.option.name}`"
            :checked="valueOf(one.option) === state.value"
            :data-testid="`rendering-option-${one.option.name}-${state.value}`"
            @change="emit('choose', one.option.name, state.value)"
          >
          {{ state.label }}
        </label>
        <span class="hint">{{ one.hint }}</span>
      </div>
    </section>
    <section
      v-if="choices.length"
      class="rendering-options"
      data-testid="diagram-rendering-options"
    >
      <h4>Drawing</h4>
      <label
        v-for="option in choices"
        :key="option.name"
        class="option"
        :title="option.description"
      >
        <span class="label">{{ option.label }}</span>
        <select
          :value="valueOf(option)"
          :data-testid="`rendering-option-${option.name}`"
          @change="emit('choose', option.name, ($event.target as HTMLSelectElement).value)"
        >
          <option
            v-for="value in option.values"
            :key="value.value"
            :value="value.value"
          >
            {{ value.label }}
          </option>
        </select>
      </label>
    </section>
  </div>
</template>

<style scoped>
.rendering-options { margin: 12px 0; }
.rendering-options h4 { margin: 0 0 6px; font-size: 13px; }
.option { display: flex; align-items: center; gap: 8px; margin: 4px 0; font-size: 12px; }
.label { min-width: 110px; color: var(--muted); }
.states { flex-wrap: wrap; }
.states label { display: inline-flex; align-items: center; gap: 4px; }
.hint { flex-basis: 100%; color: var(--muted); }
</style>
