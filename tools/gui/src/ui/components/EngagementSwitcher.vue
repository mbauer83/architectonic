<script setup lang="ts">
import { computed, ref } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { useAccess } from '../composables/useAccess'
import { useDropdownMenu } from '../composables/useDropdownMenu'
import { addressIn, offersAChoice, sectionOf } from '../router/engagementAddress'
import { ADMINISTRATION_ADDRESSES } from '../router/accountAddresses'

/**
 * Which engagement this page is in, after the brand, and the way to another.
 *
 * Where the reader may open several it is a menu of only those; with one it is the name alone. A
 * single-user installation, which serves no accounts, shows nothing. Choosing opens the same section of
 * the other engagement — a new document, so nothing this page read of the first engagement is carried
 * into the second. A system administrator also finds *Manage engagements* at the foot of the menu.
 */
const { state, servesAccounts } = useAccess()
const route = useRoute()
const root = ref<HTMLElement | null>(null)
const toggle = ref<HTMLElement | null>(null)
const { open, onMenuKey, onToggleKey } = useDropdownMenu(root, toggle)

const current = computed(() => state.value?.engagement ?? state.value?.engagements[0] ?? null)
const several = computed(() => offersAChoice(state.value))
const engagements = computed(() => state.value?.engagements ?? [])
const manages = computed(() => state.value?.principal?.system_administrator === true)

const choose = (name: string): void => {
  open.value = false
  if (name !== current.value) window.location.assign(addressIn(name, sectionOf(route.path)))
}
</script>

<template>
  <div
    v-if="servesAccounts && current"
    ref="root"
    class="engagement"
    data-testid="engagement-switcher"
  >
    <span
      v-if="!several"
      class="engagement__name"
    >{{ current }}</span>
    <template v-else>
      <button
        ref="toggle"
        type="button"
        class="engagement__toggle"
        aria-haspopup="menu"
        :aria-expanded="open"
        :aria-label="`Engagement: ${current}`"
        @click="open = !open"
        @keydown="onToggleKey"
      >
        {{ current }} ▾
      </button>
      <div
        v-if="open"
        class="engagement__menu"
        role="menu"
        aria-label="Engagements you can read"
        @keydown="onMenuKey"
      >
        <span class="engagement__heading">Engagements you can read</span>
        <button
          v-for="name in engagements"
          :key="name"
          type="button"
          role="menuitem"
          class="engagement__item"
          :class="{ 'engagement__item--current': name === current }"
          @click="choose(name)"
        >
          {{ name }}
          <span
            v-if="name === current"
            class="engagement__aside"
          >current</span>
        </button>
        <RouterLink
          v-if="manages"
          role="menuitem"
          class="engagement__item engagement__manage"
          :to="ADMINISTRATION_ADDRESSES.engagements"
          @click="open = false"
        >
          Manage engagements
        </RouterLink>
      </div>
    </template>
  </div>
</template>

<style scoped>
.engagement { position: relative; flex-shrink: 0; font-size: 13px; color: var(--nav-text); }
.engagement::before { content: '/'; color: var(--nav-link); margin-right: 10px; }
.engagement__toggle {
  font: inherit; color: var(--nav-text); padding: 3px 8px; border: 1px solid var(--nav-field-border);
  border-radius: 4px; background: transparent; cursor: pointer; white-space: nowrap;
}
.engagement__toggle:hover, .engagement__toggle[aria-expanded="true"] { background: var(--nav-hover); }
.engagement__menu {
  position: absolute; top: calc(100% + 6px); left: 0; z-index: 100; min-width: 260px; padding: 4px;
  display: flex; flex-direction: column; background: var(--surface); border: 1px solid var(--border-strong);
  border-radius: 8px; box-shadow: var(--shadow); color: var(--text);
}
.engagement__heading {
  padding: 6px 10px 4px; font-size: 10px; font-weight: 600; letter-spacing: .05em; text-transform: uppercase;
  color: var(--muted);
}
.engagement__item {
  display: flex; justify-content: space-between; gap: 12px; padding: 6px 10px; border: none; border-radius: 4px;
  background: none; color: var(--text); font: inherit; font-size: 13px; text-align: left; cursor: pointer;
}
.engagement__item:hover, .engagement__item:focus-visible { background: var(--hover); }
.engagement__item--current { box-shadow: inset 3px 0 0 var(--accent); }
.engagement__aside { font-size: 12px; color: var(--muted); }
.engagement__manage { border-top: 1px solid var(--hair); margin-top: 4px; color: var(--accent); text-decoration: none; }
</style>
