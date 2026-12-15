<script setup lang="ts">
import { computed } from 'vue'
import { type LineWords, lineFacts } from '../lib/readingWords'

/** What a selected relation's line states — its label, each end's role and multiplicity — as a portable file
 * shows it too (`lineFacts`). Nothing is drawn where the line states nothing. */
const props = defineProps<{ relation: LineWords }>()
const facts = computed(() => lineFacts(props.relation))
</script>

<template>
  <dl
    v-if="facts.length > 0"
    class="line-facts"
    data-testid="relation-line-facts"
  >
    <template
      v-for="[heading, words] in facts"
      :key="heading"
    >
      <dt>{{ heading }}</dt>
      <dd>{{ words }}</dd>
    </template>
  </dl>
</template>

<style scoped>
.line-facts { display: grid; grid-template-columns: auto 1fr; gap: 2px 10px; margin: 0 0 8px; font-size: 12px; }
.line-facts dt { color: var(--muted); }
.line-facts dd { margin: 0; color: var(--text-2); overflow-wrap: anywhere; }
</style>
