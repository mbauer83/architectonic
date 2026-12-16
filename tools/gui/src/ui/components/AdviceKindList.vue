<script setup lang="ts">
/**
 * Open advice one line per kind, each a button that opens to that kind's items and closes again — so a list
 * of findings never opens as a wall. An item about a derived relationship reads in words from the data the
 * rule sent (`adviceItemWords`), never from its prose message.
 *
 * The element's page and a promotion's dry run both show advice this way. What differs is said by the caller:
 * the `item` slot to put more beside an item's words (the dry run names the element each is about), and the
 * `kind` slot for what an opened kind offers beneath its items (the element's page, accepting it).
 */

import { computed, ref } from 'vue'
import type { AdviceFinding, AdviceKindReading } from '../../domain/schemas/entities'
import { type AdviceItemWords, adviceGroups, adviceItemWords } from './entityAdvice'

const props = defineProps<{ kinds: readonly AdviceKindReading[]; open: readonly AdviceFinding[] }>()

defineSlots<{
  item?: (scope: { finding: AdviceFinding; words: AdviceItemWords }) => unknown
  kind?: (scope: { code: string }) => unknown
}>()

const groups = computed(() =>
  adviceGroups(props).map((group) => ({
    ...group, readings: group.items.map((finding) => ({ finding, words: adviceItemWords(finding) })),
  })))

const opened = ref<ReadonlySet<string>>(new Set())
const isOpen = (code: string) => opened.value.has(code)
const toggle = (code: string) => {
  const next = new Set(opened.value)
  if (!next.delete(code)) next.add(code)
  opened.value = next
}
</script>

<template>
  <ul class="advice-kinds">
    <li
      v-for="group in groups"
      :key="group.code"
      class="advice-kind"
      data-testid="advice-kind"
      :data-code="group.code"
    >
      <button
        type="button"
        class="kind-summary"
        :aria-expanded="isOpen(group.code)"
        :aria-controls="`advice-items-${group.code}`"
        :title="group.title"
        @click="toggle(group.code)"
      >
        <span
          class="kind-caret"
          aria-hidden="true"
        >{{ isOpen(group.code) ? '▾' : '▸' }}</span>
        {{ group.summary }}
      </button>
      <div
        v-if="isOpen(group.code)"
        :id="`advice-items-${group.code}`"
        class="kind-body"
      >
        <ul class="advice-items">
          <li
            v-for="(reading, at) in group.readings"
            :key="`${group.code}-${at}`"
            class="advice-item"
            data-testid="advice-item"
          >
            <slot
              name="item"
              :finding="reading.finding"
              :words="reading.words"
            />
            <span class="advice-lead">{{ reading.words.lead }}</span>
            <span
              v-if="reading.words.chain"
              class="advice-chain"
            >— {{ reading.words.chain }}</span>
          </li>
        </ul>
        <slot
          name="kind"
          :code="group.code"
        />
      </div>
    </li>
  </ul>
</template>

<style scoped>
.advice-kinds, .advice-items {
  list-style: none; display: flex; flex-direction: column; gap: 4px; padding: 0; margin: 0;
}
.kind-summary {
  background: none; border: none; padding: 0; cursor: pointer; font: inherit; color: var(--text);
  text-align: start; display: inline-flex; gap: 6px; align-items: baseline;
}
.kind-summary:focus-visible { outline: 2px solid var(--accent-strong); outline-offset: 2px; }
.kind-caret { color: var(--muted); }
.kind-body { margin: 6px 0 4px 16px; display: flex; flex-direction: column; gap: 6px; }
.advice-item { font-size: 12px; line-height: 1.5; }
.advice-lead { color: var(--text); font-weight: 600; margin-right: 6px; }
.advice-chain { color: var(--text-2, var(--muted)); }
</style>
