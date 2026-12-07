<script setup lang="ts">
/**
 * One address an attribute holds, drawn in the state it was resolved to.
 *
 * Internal: a link through the product's own page for the artifact. External: a link that opens in a
 * new tab and says that it leaves the product. Unresolvable: the address as written, marked, with the
 * reason it leads nowhere — the fact W155 reports of a link in prose.
 */
import { computed } from 'vue'
import type { AttributeLink } from '../../domain/schemas/entities'
import { attributeLinkTarget } from './attributeLinkTarget'

const props = defineProps<{ link: AttributeLink }>()

const target = computed(() => attributeLinkTarget(props.link))
</script>

<template>
  <RouterLink
    v-if="target.state === 'internal'"
    :to="{ path: target.to }"
    class="attribute-link attribute-link--internal"
    data-link-state="internal"
  >
    {{ link.text }}
  </RouterLink>
  <a
    v-else-if="target.state === 'external'"
    :href="target.href"
    target="_blank"
    rel="noopener noreferrer external"
    class="attribute-link attribute-link--external"
    data-link-state="external"
    :title="`Opens ${target.href} outside the application`"
  >
    {{ link.text }}<span
      class="attribute-link__leaves"
      aria-hidden="true"
    >&#8599;</span><span class="visually-hidden"> (opens outside the application)</span>
  </a>
  <span
    v-else
    class="attribute-link attribute-link--unresolvable"
    data-link-state="unresolvable"
    :title="target.reason"
  >
    <span class="attribute-link__text">{{ link.text }}</span>
    <span class="attribute-link__reason">unresolvable: {{ target.reason }}</span>
  </span>
</template>

<style scoped>
.attribute-link { font-size: 13px; overflow-wrap: anywhere; }
.attribute-link--internal { color: var(--accent-strong); font-weight: 600; }
.attribute-link--external { color: var(--accent-strong); }
.attribute-link__leaves { margin-left: 2px; font-size: 11px; }
.attribute-link--unresolvable { display: inline-flex; flex-wrap: wrap; gap: 6px; align-items: baseline; }
.attribute-link--unresolvable .attribute-link__text { color: var(--muted); text-decoration: line-through dotted; }
.attribute-link__reason { font-size: 12px; color: var(--danger-strong); }
.visually-hidden {
  position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap;
}
</style>
