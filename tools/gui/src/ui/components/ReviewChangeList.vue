<script setup lang="ts">
/**
 * The changes of one review, as one listbox with checkable options, grouped Open, Cannot be accepted,
 * Accepted and Rejected; a select-all box in its header.
 *
 * Keyboard: Up and Down move the roving focus, Space checks or unchecks, Enter moves into the detail pane.
 * A change that cannot be accepted stays focusable, with its reason tied to it, so the reason is reachable
 * without a mouse. Standing is said in words on every row, never by colour alone.
 */
import { computed, nextTick, ref } from 'vue'
import type { ReviewedChange } from '../../domain/schemas/reviews'
import {
  GROUPS, blockedReason, includedBecause, isSelectable, keyOf, selectAllState, type ReviewSelection,
} from '../../domain/reviewSelection'
import { STANDING_WORDS, kindLabel } from '../views/ReviewView.helpers'

const props = defineProps<{
  changes: readonly ReviewedChange[]
  selection: ReviewSelection
  focused: string | null
  opened: ReadonlySet<string>
}>()
const emit = defineEmits<{ toggle: [ReviewedChange], focus: [ReviewedChange], enter: [], toggleAll: [] }>()

const options = ref<HTMLElement[]>([])
const ordered = computed(() => GROUPS.flatMap((group) => props.changes.filter(group.holds)))
const grouped = computed(() => GROUPS.map((group) => ({ ...group, changes: props.changes.filter(group.holds) }))
  .filter((group) => group.changes.length > 0))
const allState = computed(() => selectAllState(props.changes, props.selection))
const selectable = computed(() => props.changes.filter(isSelectable).length)
const notSelectable = computed(() => props.changes.filter((change) =>
  change.standing === 'open' && !isSelectable(change) || change.standing === 'moved_upstream'))
const neededBy = (change: ReviewedChange): string => includedBecause(props.changes, props.selection, change).join(', ')
const movesWith = (change: ReviewedChange): number => change.moves_with.length
const isSelected = (change: ReviewedChange) =>
  props.selection.chosen.has(keyOf(change)) || props.selection.included.has(keyOf(change))
const isIncluded = (change: ReviewedChange) => props.selection.included.has(keyOf(change))
/** Open or moved under: the reason it cannot be accepted is worth saying. A decided change says its standing. */
const isUndecided = (change: ReviewedChange) => change.standing === 'open' || change.standing === 'moved_upstream'

const move = async (by: number): Promise<void> => {
  const at = ordered.value.findIndex((change) => keyOf(change) === props.focused)
  const next = ordered.value[Math.min(Math.max(at + by, 0), ordered.value.length - 1)]
  if (!next) return
  emit('focus', next)
  await nextTick()
  options.value.find((option) => option.dataset.key === keyOf(next))?.focus()
}

const onKey = (event: KeyboardEvent, change: ReviewedChange): void => {
  const acts: Record<string, () => void> = {
    ArrowDown: () => void move(1),
    ArrowUp: () => void move(-1),
    ' ': () => emit('toggle', change),
    Enter: () => emit('enter'),
  }
  const act = acts[event.key]
  if (!act) return
  event.preventDefault()
  act()
}
</script>

<template>
  <div class="review-list">
    <label class="review-list__all">
      <input
        type="checkbox"
        :checked="allState === 'checked'"
        :indeterminate="allState === 'mixed'"
        :disabled="selectable === 0"
        data-testid="review-select-all"
        @change="emit('toggleAll')"
      >
      Select all {{ selectable }} that can be accepted
    </label>
    <ul
      v-if="notSelectable.length > 0"
      class="review-list__why"
    >
      <li
        v-for="change in notSelectable"
        :key="keyOf(change)"
      >
        {{ change.name }}: {{ blockedReason(change) }}
      </li>
    </ul>
    <ul
      class="review-list__box"
      role="listbox"
      aria-multiselectable="true"
      aria-label="Changes in this review"
    >
      <template
        v-for="group in grouped"
        :key="group.id"
      >
        <li
          class="review-list__group"
          role="presentation"
        >
          {{ group.label }}
        </li>
        <li
          v-for="change in group.changes"
          :key="keyOf(change)"
          ref="options"
          :data-key="keyOf(change)"
          class="review-row"
          :class="{ 'review-row--focused': focused === keyOf(change) }"
          role="option"
          :aria-selected="isSelected(change)"
          :aria-disabled="!isSelectable(change)"
          :aria-describedby="`review-why-${change.kind}-${change.digest}`"
          :tabindex="focused === keyOf(change) ? 0 : -1"
          data-testid="review-change"
          @click="emit('focus', change)"
          @keydown="onKey($event, change)"
        >
          <input
            v-if="group.id === 'open' || group.id === 'blocked'"
            type="checkbox"
            tabindex="-1"
            :checked="isSelected(change)"
            :disabled="!isSelectable(change)"
            :aria-label="`Select ${change.name}`"
            @click.stop="emit('toggle', change)"
          >
          <span
            v-else
            aria-hidden="true"
          />
          <span class="review-row__name">{{ change.name }}</span>
          <span class="review-row__kind">{{ kindLabel(change) }}</span>
          <span
            :id="`review-why-${change.kind}-${change.digest}`"
            class="review-row__standing"
          >
            <template v-if="isIncluded(change)">included: needed by {{ neededBy(change) }}</template>
            <template v-else-if="isUndecided(change) && blockedReason(change)">{{ blockedReason(change) }}</template>
            <template v-else>{{ STANDING_WORDS[change.standing] }}</template>
            <template v-if="movesWith(change) > 0"> · moves together with {{ movesWith(change) }}</template>
            <template v-if="isSelected(change) && !opened.has(keyOf(change))"> · not yet opened</template>
          </span>
        </li>
      </template>
    </ul>
  </div>
</template>

<style scoped>
.review-list { display: grid; gap: 0.5rem; }
.review-list__all { display: flex; gap: 0.5rem; align-items: center; font-weight: 600; font-size: 0.9rem; }
.review-list__why { margin: 0; padding-left: 1.2rem; color: var(--muted); font-size: 0.8rem; }
.review-list__box { list-style: none; margin: 0; padding: 0; border: 1px solid var(--border); border-radius: 6px; }
.review-list__group {
  padding: 0.35rem 0.6rem; font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.04em;
  color: var(--muted); background: var(--soft);
}
.review-row {
  display: grid; grid-template-columns: auto 1fr auto; gap: 0.1rem 0.5rem; align-items: baseline;
  padding: 0.45rem 0.6rem; border-top: 1px solid var(--border); cursor: pointer;
}
.review-row--focused { outline: 2px solid var(--accent); outline-offset: -2px; }
.review-row__name { font-weight: 600; }
.review-row__kind { color: var(--muted); font-size: 0.8rem; }
.review-row__standing { grid-column: 2 / -1; font-size: 0.8rem; color: var(--text-2); }
</style>
