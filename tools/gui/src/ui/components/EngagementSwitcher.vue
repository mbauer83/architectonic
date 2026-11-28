<script setup lang="ts">
import { computed } from 'vue'
import { useAccess } from '../composables/useAccess'
import { addressIn, offersAChoice } from '../router/engagementAddress'

/**
 * Which engagement this page is in, and the way to another.
 *
 * Shown only where the reader may open more than one: an installation with one engagement has nothing
 * to choose and nothing to be told. Choosing loads the other engagement's start page — a new document,
 * so nothing this page read of the first engagement is carried into the second.
 */
const { state } = useAccess()
const shown = computed(() => offersAChoice(state.value))
const current = computed(() => state.value?.engagement ?? '')
const engagements = computed(() => state.value?.engagements ?? [])

const open = (event: Event): void => {
  const chosen = (event.target as HTMLSelectElement).value
  if (chosen !== current.value) window.location.assign(addressIn(chosen, '/'))
}
</script>

<template>
  <label
    v-if="shown"
    class="engagement"
    data-testid="engagement-switcher"
  >
    <span class="engagement__label">Engagement</span>
    <select
      class="engagement__choice"
      :value="current"
      aria-label="Engagement"
      @change="open"
    >
      <option
        v-for="name in engagements"
        :key="name"
        :value="name"
      >
        {{ name }}
      </option>
    </select>
  </label>
</template>

<style scoped>
.engagement { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; color: var(--text-muted); }
.engagement__choice {
  font: inherit; font-weight: 600; color: var(--text); background: var(--bg);
  border: 1px solid var(--border); border-radius: 4px; padding: 2px 6px;
}
</style>
