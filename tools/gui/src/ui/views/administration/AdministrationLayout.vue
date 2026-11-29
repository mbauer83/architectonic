<script setup lang="ts">
/**
 * Administration: its own navigation on the left, listing only the sections the caller administers,
 * grouped as People, Access, Records, Credentials and Deployment, with the way back to the model.
 */
import { computed } from 'vue'
import { RouterLink, RouterView } from 'vue-router'
import { useAccess } from '../../composables/useAccess'
import { administrationScope } from '../../../domain/accessRoles'
import { sectionsFor, type SectionEntry } from '../../router/administrationRoutes'
import { ADMINISTRATION_ADDRESSES } from '../../router/accountAddresses'

const { state } = useAccess()
const scope = computed(() => administrationScope(state.value))
const where = computed(() => (scope.value?.kind === 'engagement' ? scope.value.engagement : 'This deployment'))

const grouped = computed(() => {
  const groups = new Map<string | null, SectionEntry[]>()
  for (const entry of sectionsFor(scope.value)) groups.set(entry.group, [...(groups.get(entry.group) ?? []), entry])
  return [...groups.entries()].map(([heading, entries]) => ({ heading, entries }))
})
</script>

<template>
  <div class="administration">
    <nav
      class="administration__nav"
      aria-label="Administration"
      data-testid="administration-nav"
    >
      <h1 class="administration__title">
        Administration
      </h1>
      <p class="administration__where">
        {{ where }}
      </p>
      <template
        v-for="group in grouped"
        :key="group.heading ?? 'top'"
      >
        <h2
          v-if="group.heading"
          class="administration__group"
        >
          {{ group.heading }}
        </h2>
        <RouterLink
          v-for="entry in group.entries"
          :key="entry.section"
          class="administration__link"
          :to="ADMINISTRATION_ADDRESSES[entry.section]"
          exact-active-class="administration__link--current"
        >
          {{ entry.label }}
        </RouterLink>
      </template>
      <RouterLink
        class="administration__back"
        to="/"
      >
        ← Back to the model
      </RouterLink>
    </nav>
    <section class="administration__page">
      <RouterView />
    </section>
  </div>
</template>

<style scoped>
.administration { display: grid; grid-template-columns: 200px 1fr; gap: 28px; align-items: start; }
.administration__nav { position: sticky; top: 72px; display: flex; flex-direction: column; gap: 2px; }
.administration__title { font-size: 16px; font-weight: 700; margin: 0; }
.administration__where { font-size: 12px; color: var(--muted); margin: 2px 0 12px; }
.administration__group {
  font-size: 10px; font-weight: 600; letter-spacing: .06em; text-transform: uppercase; color: var(--muted);
  margin: 14px 0 4px;
}
.administration__link { padding: 5px 10px; font-size: 13px; color: var(--text-2); border-radius: 5px; }
.administration__link:hover { background: var(--hover); text-decoration: none; }
.administration__link--current {
  color: var(--accent); font-weight: 600; background: var(--accent-soft); box-shadow: inset 3px 0 0 var(--accent);
}
.administration__back {
  margin-top: 18px; padding-top: 12px; border-top: 1px solid var(--hair); font-size: 13px; color: var(--text-2);
}
.administration__page { min-width: 0; }
@media (max-width: 820px) {
  .administration { grid-template-columns: 1fr; }
  .administration__nav { position: static; }
}
</style>
