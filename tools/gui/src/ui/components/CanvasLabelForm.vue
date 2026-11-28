<script setup lang="ts">
/**
 * One label typed in place on the canvas — a box's, a relation's — with its text selected to type over.
 * Enter keeps it, Escape is the popover's to cancel. *before* is drawn ahead of the field and is never in
 * it: a relation's multiplicity, which its label is drawn after (02·5). Where the part has a list to choose from as
 * it is named (a lifeline's kinds, SQ-2), the list is under the field: `↑`/`↓` in the field move through it, and
 * the choice is kept with the label. A warning about what is typed is said under the field and never stops `Enter`.
 * Further fields of the same part may follow in one strip (a decision's then and else labels, AC-11), `Tab` between
 * them; with *onward*, `Tab` out of the last field keeps what is typed and moves on to name the next part (AC-2).
 */
import { computed, nextTick, onMounted, reactive, ref } from 'vue'
import type { NamingField } from '../../domain/canvasProperties'

const props = defineProps<{
  title: string
  value: string
  /** The field's accessible name. */
  field: string
  before?: string
  note?: string
  /** Whether an empty label may be kept: a relation's label may be cleared, a box's may not. */
  optional?: boolean
  /** Values to choose one of while naming, and the one chosen now; none where the part has no such list. */
  choices?: readonly string[]
  chosen?: string
  /** The list's accessible name ("Kind"). */
  choiceField?: string
  /** What to say under the field of what is typed, without refusing it (a name the workspace has, W333). */
  warn?: (typed: string) => string | null
  /** Further fields typed in the same strip, after the first. */
  also?: readonly NamingField[]
  /** Whether `Tab` out of the last field keeps what is typed and names the next part. */
  onward?: boolean
}>()
const emit = defineEmits<{
  keep: [text: string, chosen: string | null, also: Readonly<Record<string, string>>, onward: boolean]
  cancel: []
}>()
const more = reactive<Record<string, string>>(
  Object.fromEntries((props.also ?? []).map((one) => [one.field, one.value])))

const text = ref(props.value)
const warning = computed(() => props.warn?.(text.value) ?? null)
const choice = ref<string | null>(props.chosen ?? props.choices?.[0] ?? null)
const step = (event: KeyboardEvent) => {
  const values = props.choices ?? []
  const by = event.key === 'ArrowDown' ? 1 : event.key === 'ArrowUp' ? -1 : 0
  if (!values.length || by === 0) return
  event.preventDefault()
  choice.value = values[(values.indexOf(choice.value ?? '') + by + values.length) % values.length]
}
const input = ref<HTMLInputElement | null>(null)
onMounted(async () => {
  await nextTick()
  input.value?.select()
})
const keep = (onward = false) => {
  if (props.optional || text.value.trim()) {
    emit('keep', text.value.trim(), props.choices?.length ? choice.value : null, { ...more }, onward)
  }
}
/** `Tab` forwards out of the last field: keep, and name the next part. */
const tabbed = (event: KeyboardEvent, last: boolean) => {
  if (!props.onward || !last || event.key !== 'Tab' || event.shiftKey) return
  event.preventDefault()
  keep(true)
}
</script>

<template>
  <form
    class="cp-form"
    :class="{ 'cp-strip': also?.length }"
    @submit.prevent="keep()"
  >
    <h3 class="cp-title">
      {{ title }}
    </h3>
    <label class="cp-field"><span>{{ field }}</span><span class="label-row">
      <span
        v-if="before"
        class="label-before"
      >{{ before }}</span>
      <input
        ref="input"
        v-model="text"
        class="cp-input"
        :aria-label="field"
        :required="!optional"
        @keydown="step($event); tabbed($event, !also?.length)"
      >
    </span></label>
    <label
      v-for="(one, at) in also ?? []"
      :key="one.field"
      class="cp-field"
    ><span>{{ one.label }}</span><input
      v-model="more[one.field]"
      class="cp-input"
      :aria-label="one.label"
      @keydown="tabbed($event, at === (also?.length ?? 0) - 1)"
    ></label>
    <p
      v-if="warning"
      class="warning"
      role="status"
      data-testid="label-form-warning"
    >
      {{ warning }}
    </p>
    <ul
      v-if="choices?.length"
      class="choices"
      role="listbox"
      :aria-label="choiceField"
    >
      <li
        v-for="one in choices"
        :key="one"
        role="option"
        :aria-selected="one === choice"
        :class="{ current: one === choice }"
        data-testid="label-form-choice"
        @mousedown.prevent="choice = one"
      >
        {{ one }}
      </li>
    </ul>
    <p
      v-if="note"
      class="cp-note"
    >
      {{ note }}
    </p>
    <div class="cp-row-end">
      <button
        type="button"
        class="cp-btn"
        @click="emit('cancel')"
      >
        Cancel
      </button>
      <button
        type="submit"
        class="cp-btn cp-btn--primary"
      >
        Keep <kbd>↵</kbd>
      </button>
    </div>
  </form>
</template>

<style scoped>
.choices { margin: 0; padding: 2px 0; list-style: none; max-height: 180px; overflow: auto; font-size: 12px;
  border: 1px solid var(--hair, var(--border)); border-radius: 5px; }
.choices li { padding: 3px 10px; cursor: pointer; }
.choices li.current { background: var(--accent-soft, #eff6ff); color: var(--accent-strong, #1d4ed8); }
.warning { margin: 0; color: var(--warn-text, #92400e); font-size: 12px; }
.label-row { display: flex; gap: 6px; align-items: center; min-width: 0; }
/* A strip: its fields side by side under one title (AC-11); everything else spans the row. */
.cp-strip { display: grid; grid-template-columns: repeat(3, minmax(96px, 1fr)); column-gap: 8px; }
.cp-strip > :not(.cp-field) { grid-column: 1 / -1; }
.label-before { flex: none; color: var(--muted); font-variant-numeric: tabular-nums; }
</style>
