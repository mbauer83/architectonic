<script setup lang="ts">
/**
 * Linking a part to another stored diagram (SQ-26, owner OD-ref): the parts it covers as checkboxes, those it should
 * cover checked to begin with, then "refers to:" with a type-ahead over the stored diagrams of the one type the link
 * takes — `↑`/`↓` move through the matches, `Enter` keeps the highlighted one — and *Keep* once a diagram is chosen
 * and a part is checked. `Esc` cancels. Where no stored diagram is named exactly as typed, the last match is
 * "+ New sequence diagram '…', opened after Save": kept, it is a new diagram the session creates at Save (`create`).
 *
 * Separate from the entity picker (`EntityPickerInput`), which searches the model's elements; no picker of stored
 * diagrams existed. Names no type: the form is the registered canvas's (`domain/canvasMenu.ts`).
 */
import { computed, inject, nextTick, onMounted, ref } from 'vue'
import { Effect, Exit } from 'effect'
import type { DiagramLinkForm, LinkedDiagram } from '../../domain/canvasMenu'
import { modelServiceKey } from '../keys'
import CanvasPartChecks from './CanvasPartChecks.vue'

const props = defineProps<{ form: DiagramLinkForm }>()
const emit = defineEmits<{
  keep: [parts: readonly string[], diagram: LinkedDiagram]
  create: [parts: readonly string[], name: string]
  close: []
}>()
const svc = inject(modelServiceKey)!

/** A stored diagram, or a new one named as typed (created at Save). */
type Choice = { readonly stored: LinkedDiagram } | { readonly created: string }
const nameOf = (choice: Choice): string => ('stored' in choice ? choice.stored.name : choice.created)

const checked = ref<readonly string[]>(props.form.parts.filter((one) => one.checked).map((one) => one.id))
const typed = ref(props.form.current?.name ?? '')
const chosen = ref<Choice | null>(props.form.current ? { stored: props.form.current } : null)
const stored = ref<readonly LinkedDiagram[]>([])
const at = ref(0)
const field = ref<HTMLInputElement | null>(null)

onMounted(async () => {
  await nextTick()
  field.value?.focus()
  const exit = await Effect.runPromiseExit(svc.listDiagrams({ diagram_type: props.form.diagramType }))
  if (Exit.isSuccess(exit)) stored.value = exit.value.items.map((one) => ({ id: one.artifact_id, name: one.name }))
})

/** The stored diagrams whose name holds what is typed, the closest first, then a new one where none is named so. */
const options = computed((): readonly Choice[] => {
  const words = typed.value.trim().toLowerCase()
  const found = stored.value.filter((one) => one.name.toLowerCase().includes(words))
    .sort((a, b) => Number(!a.name.toLowerCase().startsWith(words)) - Number(!b.name.toLowerCase().startsWith(words)))
    .slice(0, 8).map((one): Choice => ({ stored: one }))
  const named = found.some((one) => nameOf(one).toLowerCase() === words)
  return words && !named ? [...found, { created: typed.value.trim() }] : found
})
const labelOf = (choice: Choice): string => ('stored' in choice ? choice.stored.name
  : `+ New ${props.form.diagramNoun} “${choice.created}”, opened after Save`)
const keyOf = (choice: Choice): string => ('stored' in choice ? choice.stored.id : '+new')
const choose = (choice: Choice) => {
  chosen.value = choice
  typed.value = nameOf(choice)
}
const ready = computed(() => chosen.value !== null && nameOf(chosen.value) === typed.value
  && (props.form.parts.length === 0 || checked.value.length > 0))
const keep = () => {
  const choice = chosen.value
  if (!ready.value || !choice) return
  const parts = props.form.parts.map((one) => one.id).filter((id) => checked.value.includes(id))
  if ('stored' in choice) emit('keep', parts, choice.stored)
  else emit('create', parts, choice.created)
}
const same = (a: Choice | null, b: Choice): boolean => a !== null && keyOf(a) === keyOf(b) && nameOf(a) === nameOf(b)
const key = (event: KeyboardEvent) => {
  const count = options.value.length
  if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    if (count) at.value = (at.value + (event.key === 'ArrowDown' ? 1 : -1) + count) % count
  } else if (event.key === 'Enter') {
    const highlighted = options.value[at.value]
    if (highlighted && !same(chosen.value, highlighted)) choose(highlighted)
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
    <CanvasPartChecks
      v-if="form.parts.length"
      v-model="checked"
      :legend="form.partsLabel"
      :parts="form.parts"
    />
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
      v-if="options.length && (!chosen || nameOf(chosen) !== typed)"
      class="matches"
      role="listbox"
      aria-label="Stored diagrams"
    >
      <li
        v-for="(one, index) in options"
        :key="keyOf(one)"
        role="option"
        :aria-selected="index === at"
        :class="{ current: index === at, new: 'created' in one }"
        :data-testid="'stored' in one ? 'diagram-link-match' : 'diagram-link-new'"
        @mousedown.prevent="choose(one)"
      >
        {{ labelOf(one) }}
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
.matches { margin: 0; padding: 2px 0; list-style: none; max-height: 180px; overflow: auto; font-size: 12px;
  border: 1px solid var(--hair, var(--border)); border-radius: 5px; }
.matches li { padding: 3px 10px; cursor: pointer; }
.matches li.new { color: var(--text-muted); }
.matches li.current { background: var(--accent-soft, #eff6ff); color: var(--accent-strong, #1d4ed8); }
</style>
