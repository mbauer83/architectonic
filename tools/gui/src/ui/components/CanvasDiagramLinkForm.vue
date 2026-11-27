<script setup lang="ts">
/**
 * Linking a part to another stored diagram (SQ-26, owner OD-ref): the parts it covers as checkboxes, those it should
 * cover checked to begin with, then "refers to:" with a type-ahead over the stored diagrams of the one type the link
 * takes — `↑`/`↓` move through the matches, `Enter` keeps the highlighted one — and *Keep* once a diagram is chosen
 * and a part is checked. `Esc` cancels.
 *
 * Separate from the entity picker (`EntityPickerInput`), which searches the model's elements; no picker of stored
 * diagrams existed. Names no type: the form is the registered canvas's (`domain/canvasMenu.ts`).
 */
import { computed, inject, nextTick, onMounted, ref } from 'vue'
import { Effect, Exit } from 'effect'
import type { DiagramLinkForm, LinkedDiagram } from '../../domain/canvasMenu'
import { modelServiceKey } from '../keys'

const props = defineProps<{ form: DiagramLinkForm }>()
const emit = defineEmits<{ keep: [parts: readonly string[], diagram: LinkedDiagram]; close: [] }>()
const svc = inject(modelServiceKey)!

const checked = ref<readonly string[]>(props.form.parts.filter((one) => one.checked).map((one) => one.id))
const typed = ref(props.form.current?.name ?? '')
const chosen = ref<LinkedDiagram | null>(props.form.current)
const stored = ref<readonly LinkedDiagram[]>([])
const at = ref(0)
const field = ref<HTMLInputElement | null>(null)

onMounted(async () => {
  await nextTick()
  field.value?.focus()
  const exit = await Effect.runPromiseExit(svc.listDiagrams({ diagram_type: props.form.diagramType }))
  if (Exit.isSuccess(exit)) stored.value = exit.value.items.map((one) => ({ id: one.artifact_id, name: one.name }))
})

/** The stored diagrams whose name holds what is typed, the closest first. */
const matches = computed(() => {
  const words = typed.value.trim().toLowerCase()
  return stored.value.filter((one) => one.name.toLowerCase().includes(words))
    .sort((a, b) => Number(!a.name.toLowerCase().startsWith(words)) - Number(!b.name.toLowerCase().startsWith(words)))
    .slice(0, 8)
})
const choose = (diagram: LinkedDiagram) => {
  chosen.value = diagram
  typed.value = diagram.name
}
const toggle = (id: string) => {
  checked.value = checked.value.includes(id) ? checked.value.filter((one) => one !== id) : [...checked.value, id]
}
const ready = computed(() => chosen.value !== null && chosen.value.name === typed.value
  && (props.form.parts.length === 0 || checked.value.length > 0))
const keep = () => {
  if (ready.value && chosen.value) emit('keep', props.form.parts.map((one) => one.id)
    .filter((id) => checked.value.includes(id)), chosen.value)
}
const key = (event: KeyboardEvent) => {
  const count = matches.value.length
  if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    if (count) at.value = (at.value + (event.key === 'ArrowDown' ? 1 : -1) + count) % count
  } else if (event.key === 'Enter') {
    const highlighted = matches.value[at.value]
    if (highlighted && chosen.value?.id !== highlighted.id) choose(highlighted)
    else keep()
  } else if (event.key === 'Escape') {
    event.stopPropagation()
    emit('close')
  } else return
  event.preventDefault()
}
</script>

<template>
  <form
    class="cp-form link-form"
    data-testid="canvas-diagram-link"
    @submit.prevent="keep"
    @keydown.esc.stop="emit('close')"
  >
    <h3 class="cp-title">
      {{ form.title }}
    </h3>
    <fieldset
      v-if="form.parts.length"
      class="parts"
    >
      <legend>{{ form.partsLabel }}</legend>
      <label
        v-for="part in form.parts"
        :key="part.id"
      >
        <input
          type="checkbox"
          :checked="checked.includes(part.id)"
          @change="toggle(part.id)"
        >
        {{ part.label }}
      </label>
    </fieldset>
    <label class="cp-field"><span>Refers to</span>
      <input
        ref="field"
        v-model="typed"
        class="cp-input"
        aria-label="Refers to"
        placeholder="Type to find a stored diagram"
        @input="at = 0"
        @keydown="key"
      >
    </label>
    <ul
      v-if="matches.length && chosen?.name !== typed"
      class="matches"
      role="listbox"
      aria-label="Stored diagrams"
    >
      <li
        v-for="(one, index) in matches"
        :key="one.id"
        role="option"
        :aria-selected="index === at"
        :class="{ current: index === at }"
        data-testid="diagram-link-match"
        @mousedown.prevent="choose(one)"
      >
        {{ one.name }}
      </li>
    </ul>
    <div class="cp-row-end">
      <button
        type="button"
        class="cp-btn"
        @click="emit('close')"
      >
        Cancel
      </button>
      <button
        type="submit"
        class="cp-btn cp-btn--primary"
        :disabled="!ready"
      >
        Keep <kbd>↵</kbd>
      </button>
    </div>
  </form>
</template>

<style scoped>
.parts { display: flex; flex-wrap: wrap; gap: 4px 12px; margin: 0; padding: 4px 6px; border: 1px solid var(--hair);
  border-radius: 5px; font-size: 12px; }
.parts legend { padding: 0 4px; color: var(--muted); font-size: 11px; }
.matches { margin: 0; padding: 2px 0; list-style: none; max-height: 180px; overflow: auto; font-size: 12px;
  border: 1px solid var(--hair, var(--border)); border-radius: 5px; }
.matches li { padding: 3px 10px; cursor: pointer; }
.matches li.current { background: var(--accent-soft, #eff6ff); color: var(--accent-strong, #1d4ed8); }
</style>
