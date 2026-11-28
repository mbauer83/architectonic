<script setup lang="ts">
/**
 * A step the author must choose how to take (CC-B11, sketch 00·6 `00-06-choice`, 01·8 `01-08-prompt`): what it is
 * about, listed; the question; the options as sentences on radio-like cards, the first chosen; an option that needs a
 * value ("Retype them to…") completed by a list. Cancel holds the focus on arrival, so `Enter` takes nothing; the red
 * action takes the chosen option as one step; `Esc` cancels. Names no type: the prompt arrives built by the canvas.
 */
import { computed, nextTick, onMounted, ref } from 'vue'
import { type ChoicePrompt, choiceCommands } from '../../domain/canvasMenu'
import type { PartCommand } from '../../ports/diagramWriteBodies'

const props = defineProps<{ prompt: ChoicePrompt }>()
const emit = defineEmits<{ decide: [commands: readonly PartCommand[]]; cancel: [] }>()
const chosen = ref(0)
/** The value each option is completed with, by its place (unused by an option that takes none). */
const values = ref<number[]>(props.prompt.options.map(() => 0))
const cancel = ref<HTMLButtonElement | null>(null)
const commands = computed(() => {
  const option = props.prompt.options[chosen.value]
  return option ? choiceCommands(option, values.value[chosen.value] ?? 0) : []
})

onMounted(async () => {
  await nextTick()
  cancel.value?.focus()
})
const key = (event: KeyboardEvent) => {
  if (event.key !== 'Escape') return
  event.stopPropagation()
  emit('cancel')
}
</script>

<template>
  <div
    class="choice"
    role="alertdialog"
    :aria-label="prompt.title"
    data-testid="canvas-choice-prompt"
    @keydown="key"
  >
    <h3>{{ prompt.title }}</h3>
    <p>{{ prompt.lead }}</p>
    <ul>
      <li
        v-for="item in prompt.items"
        :key="item.name + item.rest"
      >
        <strong>{{ item.name }}</strong>{{ item.rest }}
      </li>
    </ul>
    <p>{{ prompt.question }}</p>
    <div
      role="radiogroup"
      :aria-label="prompt.question"
      class="choice__options"
    >
      <label
        v-for="(option, at) in prompt.options"
        :key="option.label"
        class="choice__option"
        :class="{ chosen: chosen === at }"
        data-testid="choice-option"
      >
        <input
          v-model="chosen"
          type="radio"
          :value="at"
          class="choice__radio"
        >
        <span class="choice__label">{{ option.label }}</span>
        <span
          v-if="option.detail"
          class="choice__detail"
        >{{ option.detail }}</span>
        <select
          v-if="'values' in option"
          v-model.number="values[at]"
          :aria-label="option.label"
          data-testid="choice-value"
          @change="chosen = at"
          @focus="chosen = at"
        >
          <option
            v-for="(value, index) in option.values"
            :key="value.label"
            :value="index"
          >
            {{ value.label }}
          </option>
        </select>
      </label>
    </div>
    <div class="choice__row">
      <button
        ref="cancel"
        type="button"
        @click="emit('cancel')"
      >
        Cancel
      </button>
      <button
        type="button"
        class="danger"
        data-testid="choice-action"
        @click="emit('decide', commands)"
      >
        {{ prompt.action }}
      </button>
    </div>
  </div>
</template>

<style scoped>
.choice { width: 540px; max-width: calc(100vw - 32px); padding: 16px 18px; border: 1px solid var(--border);
  border-radius: 10px; background: var(--surface); box-shadow: 0 12px 32px rgba(0, 0, 0, .2); font-size: 13px; }
.choice h3 { margin: 0 0 8px; font-size: 15px; }
.choice p { margin: 0 0 6px; }
.choice ul { margin: 0 0 8px; padding-left: 18px; max-height: 180px; overflow-y: auto; }
.choice__options { display: flex; flex-direction: column; gap: 6px; margin: 6px 0 4px; }
.choice__option { display: flex; flex-direction: column; gap: 2px; padding: 8px 10px; border: 1px solid var(--border);
  border-radius: 6px; cursor: pointer; }
.choice__option.chosen { border-color: var(--accent, #2563eb); background: var(--accent-soft, rgba(37, 99, 235, .07)); }
.choice__radio { position: absolute; opacity: 0; pointer-events: none; }
.choice__option:focus-within { outline: 2px solid var(--accent, #2563eb); outline-offset: 1px; }
.choice__label { font-weight: 600; }
.choice__detail { color: var(--text-muted); font-size: 12px; }
.choice__option select { margin-top: 4px; padding: 4px 6px; border: 1px solid var(--border); border-radius: 4px;
  background: var(--surface); color: inherit; font: inherit; }
.choice__row { display: flex; gap: 8px; justify-content: flex-end; margin-top: 10px; }
.choice__row button { padding: 5px 12px; border: 1px solid var(--border); border-radius: 6px; background: none;
  color: inherit; font: inherit; cursor: pointer; }
.choice__row button.danger { border-color: var(--danger, #b91c1c); color: var(--danger, #b91c1c);
  background: var(--danger-soft, rgba(185, 28, 28, .06)); font-weight: 600; }
</style>
