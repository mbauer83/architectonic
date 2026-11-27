<script setup lang="ts">
/**
 * The add menu at the pointer (owner 2026-11-27): a heading naming the place, then only what may be created
 * there, each entry one step. No refusal lines and no disabled entries. The arrows move (and wrap), `Home`/`End`
 * jump, `Enter` or `Space` chooses, `Esc` closes — as the canvas's other menus.
 */
import { nextTick, onMounted, ref } from 'vue'
import type { AddEntry } from '../../domain/partCommands'
import CanvasKindGlyph from './CanvasKindGlyph.vue'

const props = defineProps<{ heading: string; entries: readonly AddEntry[] }>()
const emit = defineEmits<{ choose: [entry: AddEntry]; close: [] }>()
const items = ref<HTMLButtonElement[]>([])

const focusAt = (index: number) => {
  const count = items.value.length
  if (count) items.value[(index + count) % count]?.focus()
}
const current = (): number => items.value.findIndex((item) => item === document.activeElement)
const key = (event: KeyboardEvent) => {
  const moves: Readonly<Record<string, () => number>> = {
    ArrowDown: () => current() + 1, ArrowUp: () => current() - 1, Home: () => 0, End: () => items.value.length - 1,
  }
  const target = moves[event.key]
  if (target) {
    event.preventDefault()
    focusAt(target())
  } else if (event.key === 'Escape') {
    event.stopPropagation()
    emit('close')
  }
}
onMounted(async () => {
  await nextTick()
  focusAt(0)
})
</script>

<template>
  <div
    class="add-menu"
    role="menu"
    :aria-label="props.heading"
    data-testid="canvas-add-menu"
    @keydown="key"
  >
    <p class="add-menu__heading">
      {{ props.heading }}
    </p>
    <p
      v-if="!props.entries.length"
      class="add-menu__none"
    >
      Nothing can be added here.
    </p>
    <button
      v-for="entry in props.entries"
      :key="entry.label"
      ref="items"
      type="button"
      role="menuitem"
      class="add-menu__entry"
      @click="emit('choose', entry)"
    >
      <CanvasKindGlyph
        :type="entry.kind"
        :size="14"
      />{{ entry.label }}
    </button>
  </div>
</template>

<style scoped>
.add-menu { min-width: 240px; max-width: 340px; padding: 6px; border: 1px solid var(--border); border-radius: 8px;
  background: var(--surface); box-shadow: 0 8px 24px rgba(0, 0, 0, .14); font-size: 13px; }
.add-menu__heading { margin: 4px 8px 6px; font-size: 11px; letter-spacing: .06em; text-transform: uppercase;
  color: var(--text-muted); }
.add-menu__none { margin: 4px 8px 6px; color: var(--text-muted); }
.add-menu__entry { display: flex; align-items: center; gap: 8px; width: 100%; padding: 6px 8px; border: none;
  border-radius: 6px; background: none; color: inherit; font: inherit; text-align: left; cursor: pointer; }
.add-menu__entry:hover, .add-menu__entry:focus-visible { background: var(--surface-hover, rgba(37, 99, 235, .08));
  outline: none; }
</style>
