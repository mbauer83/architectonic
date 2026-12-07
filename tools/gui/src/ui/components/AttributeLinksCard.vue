<script setup lang="ts">
/** The addresses an element's attributes hold, each drawn where it leads. */
import type { AttributeLink } from '../../domain/schemas/entities'
import AttributeLinkView from './AttributeLinkView.vue'

defineProps<{ links: readonly AttributeLink[] }>()
</script>

<template>
  <div class="card attribute-links-card">
    <h2 class="section-title">
      Addresses
    </h2>
    <ul class="attribute-links">
      <li
        v-for="(link, index) in links"
        :key="`${link.attribute}:${index}`"
        class="attribute-links__row"
      >
        <span class="attribute-links__attribute">{{ link.attribute }}</span>
        <AttributeLinkView :link="link" />
      </li>
    </ul>
  </div>
</template>

<style scoped>
.card { background: var(--surface); border-radius: 8px; border: 1px solid var(--border); }
.attribute-links-card { padding: 14px 16px; margin-bottom: 24px; }
.section-title { font-size: 14px; font-weight: 700; margin: 0 0 10px; color: var(--text); }
.attribute-links { list-style: none; display: flex; flex-direction: column; gap: 8px; }
.attribute-links__row { display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap; }
.attribute-links__attribute { font-size: 12px; color: var(--muted); min-width: 140px; }
</style>
