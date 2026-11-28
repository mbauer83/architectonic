<script setup lang="ts">
/**
 * A one-line entry parsed as typed (DT-8): the line, the suggestions for what is being typed under it (↑↓ walk them,
 * `Tab` takes one), a warning or the reason `Enter` was not taken — or will not be, said while typing — under that,
 * and a hint line naming the keys in legible key caps with room between them (owner OD-r2). Where `Enter` offers a
 * choice (an unknown type: create it, or keep it unresolved), the choices replace the suggestions. Names no type:
 * the entry is the canvas's.
 */
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import type { EntryOutcome, LineEntry } from '../../domain/canvasMenu'
import type { PartCommand } from '../../ports/diagramWriteBodies'

const props = defineProps<{ entry: LineEntry }>()
const emit = defineEmits<{ keep: [commands: readonly PartCommand[]]; close: [] }>()

const typed = ref(props.entry.initial)
const highlighted = ref(0)
const outcome = ref<EntryOutcome | null>(null)
const input = ref<HTMLInputElement | null>(null)

// What `Enter` made of the line stands until the line changes, however it changes (typed, pasted, taken).
watch(typed, () => { outcome.value = null })
const suggestions = computed(() => props.entry.suggest(typed.value))
const warning = computed(() => props.entry.warn(typed.value))
const choices = computed(() => (outcome.value && 'choices' in outcome.value ? outcome.value.choices : []))
const refused = computed(() => (outcome.value && 'refused' in outcome.value ? outcome.value.refused
  : props.entry.refuses?.(typed.value) ?? null))

const take = (text: string) => {
  typed.value = text
  highlighted.value = 0
  outcome.value = null
  void nextTick(() => input.value?.focus())
}
const enter = () => {
  const made = props.entry.make(typed.value)
  if ('commands' in made) emit('keep', made.commands)
  else outcome.value = made
}
const onKey = (event: KeyboardEvent) => {
  const count = suggestions.value.length
  if (event.key === 'ArrowDown' && count) highlighted.value = (highlighted.value + 1) % count
  else if (event.key === 'ArrowUp' && count) highlighted.value = (highlighted.value + count - 1) % count
  else if (event.key === 'Tab' && count) take(suggestions.value[highlighted.value].text)
  else if (event.key === 'Enter') enter()
  else if (event.key === 'Escape') emit('close')
  else {
    outcome.value = null
    return
  }
  event.preventDefault()
  event.stopPropagation()
}
onMounted(() => input.value?.focus())
</script>

<template>
  <div
    class="cp-form line-entry"
    data-testid="canvas-line-entry"
  >
    <h3 class="cp-title">
      {{ entry.title }}
    </h3>
    <input
      ref="input"
      v-model="typed"
      class="cp-input"
      :placeholder="entry.placeholder"
      :aria-label="entry.title"
      spellcheck="false"
      @keydown="onKey"
    >
    <ul
      v-if="choices.length"
      class="cp-list"
      data-testid="line-entry-choices"
    >
      <li
        v-for="choice in choices"
        :key="choice.label"
      >
        <button
          type="button"
          class="cp-btn cp-btn--sentence"
          @click="emit('keep', choice.commands)"
        >
          {{ choice.label }}
        </button>
      </li>
    </ul>
    <ul
      v-else-if="suggestions.length"
      class="suggestions"
      role="listbox"
      data-testid="line-entry-suggestions"
    >
      <li
        v-for="(one, index) in suggestions"
        :key="`${one.label}:${one.note}`"
        role="option"
        :aria-selected="index === highlighted"
        :class="{ on: index === highlighted }"
        @mousedown.prevent="take(one.text)"
      >
        {{ one.label }} <span class="note">{{ one.note }}</span>
      </li>
    </ul>
    <p
      v-if="refused"
      class="cp-alert"
      role="alert"
      data-testid="line-entry-refused"
    >
      {{ refused }}
    </p>
    <p
      v-else-if="warning"
      class="cp-note warn"
      data-testid="line-entry-warning"
    >
      {{ warning }}
    </p>
    <p class="keys">
      <span
        v-for="one in entry.keys"
        :key="one.key"
      ><kbd>{{ one.key }}</kbd> {{ one.does }}</span>
    </p>
  </div>
</template>

<style scoped>
.line-entry { min-width: 300px; }
.suggestions { list-style: none; margin: 4px 0 0; padding: 0; max-height: 180px; overflow: auto; }
.suggestions li { padding: 3px 8px; border-radius: 4px; cursor: pointer; font-size: 13px; }
.suggestions li.on { background: var(--accent-soft, rgba(37, 99, 235, .12)); color: var(--accent, #2563eb); }
.note { color: var(--text-muted); font-size: 11.5px; }
.warn { color: var(--warning, #b45309); }
/* The hint line: roomy, one key and its words per group, key caps drawn as caps, never as filled boxes (OD-r2). */
.keys { display: flex; flex-wrap: wrap; gap: 6px 16px; margin: 8px 0 0; font-size: 12px; color: var(--text-muted); }
.keys kbd { display: inline-block; min-width: 1.4em; padding: 0 5px; border: 1px solid var(--border);
  border-bottom-width: 2px; border-radius: 4px; background: var(--surface); color: var(--text);
  font: 600 11px/1.6 ui-monospace, monospace; text-align: center; }
</style>
