<script setup lang="ts">
/**
 * A chooser between kinds of one thing (owner OD-chooser, CC-B18): titled by what is being made ("A → B · message 7
 * of 10"), the permitted choices first, each with its key, the preselected one focused; a choice permitted with
 * advice says it beside the choice. The refused choices, if any, only in a collapsed group at the bottom, each with
 * its reason — never interleaved, never a button. The keys choose; `Esc` cancels.
 */
import { computed, nextTick, onMounted, ref } from 'vue'
import { type Chooser, type ChooserOption, chooserGroups, initialChoice } from '../../domain/canvasMenu'

const props = defineProps<{ chooser: Chooser }>()
const emit = defineEmits<{ choose: [option: ChooserOption]; close: [] }>()
const groups = computed(() => chooserGroups(props.chooser))
const items = ref<HTMLButtonElement[]>([])

const key = (event: KeyboardEvent) => {
  if (event.key === 'Escape') {
    event.stopPropagation()
    emit('close')
    return
  }
  const byKey = groups.value.permitted.find((option) => option.key?.toLowerCase() === event.key.toLowerCase())
  if (byKey && !event.ctrlKey && !event.metaKey && !event.altKey) {
    event.preventDefault()
    emit('choose', byKey)
  }
}
onMounted(async () => {
  await nextTick()
  const first = initialChoice(props.chooser)
  items.value[first ? groups.value.permitted.indexOf(first) : 0]?.focus()
})
</script>

<template>
  <div
    class="chooser"
    role="dialog"
    :aria-label="chooser.title"
    data-testid="canvas-type-chooser"
    @keydown="key"
  >
    <p class="chooser__title">
      {{ chooser.title }}
    </p>
    <button
      v-for="option in groups.permitted"
      :key="option.label"
      ref="items"
      type="button"
      class="chooser__option"
      :class="{ preselected: option.preselected }"
      data-testid="chooser-option"
      @click="emit('choose', option)"
    >
      <span class="chooser__label">{{ option.label }}</span>
      <span
        v-if="option.advice"
        class="chooser__advice"
      >ⓘ {{ option.advice }}</span>
      <kbd v-if="option.key">{{ option.key }}</kbd>
    </button>
    <details
      v-if="groups.refused.length"
      class="chooser__refused"
      data-testid="chooser-refused"
    >
      <summary>Not possible here ▸</summary>
      <p
        v-for="option in groups.refused"
        :key="option.label"
      >
        <strong>{{ option.label }}</strong> — {{ option.refused }}
      </p>
    </details>
    <button
      type="button"
      class="chooser__cancel"
      @click="emit('close')"
    >
      Cancel
    </button>
  </div>
</template>

<style scoped>
.chooser { min-width: 280px; max-width: 380px; padding: 6px; border: 1px solid var(--border); border-radius: 8px;
  background: var(--surface); box-shadow: 0 8px 24px rgba(0, 0, 0, .14); font-size: 13px; }
.chooser__title { margin: 4px 8px 6px; font-size: 11px; letter-spacing: .06em; text-transform: uppercase;
  color: var(--text-muted); }
.chooser__option { display: flex; align-items: center; gap: 8px; width: 100%; padding: 6px 8px; border: none;
  border-radius: 6px; background: none; color: inherit; font: inherit; text-align: left; cursor: pointer; }
.chooser__option:hover, .chooser__option:focus-visible { background: var(--surface-hover, rgba(37, 99, 235, .08));
  outline: none; }
.chooser__option.preselected .chooser__label { font-weight: 600; }
.chooser__label { flex: none; }
.chooser__advice { flex: 1; color: var(--accent, #2563eb); font-size: 11.5px; }
.chooser__option kbd { margin-left: auto; padding: 0 5px; border: 1px solid var(--border); border-radius: 3px;
  background: var(--surface); color: var(--text-muted); font: 11px ui-monospace, monospace; }
.chooser__refused { margin: 6px 8px 2px; border-top: 1px solid var(--border); padding-top: 6px;
  color: var(--text-muted); font-size: 12px; }
.chooser__refused summary { cursor: pointer; }
.chooser__refused p { margin: 4px 0; }
.chooser__cancel { margin: 6px 8px 2px; padding: 3px 10px; border: 1px solid var(--border); border-radius: 6px;
  background: none; color: inherit; font: inherit; cursor: pointer; }
</style>
