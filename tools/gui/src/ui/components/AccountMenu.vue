<script setup lang="ts">
/**
 * The account control at the right of the navigation bar: who is signed in, the roles they hold in this
 * engagement, and the way to everything about their own account — and, for those who administer
 * something, to Administration.
 *
 * The roles are the answer to "why can't I edit this": a control the server would refuse is not drawn,
 * and nothing takes its place; the menu says what the reader is here. Administration is listed only for
 * a caller who administers, in accent, directly under the roles.
 */
import { computed, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { useAccess } from '../composables/useAccess'
import { useDropdownMenu } from '../composables/useDropdownMenu'
import { administrationScope, initialsOf, rolesHere, scopeLabel } from '../../domain/accessRoles'
import { activeTokenCount } from '../../domain/accessTokens'
import { listTokens } from '../../adapters/http/accessClient'
import { nowInSeconds } from '../../domain/posixTime'
import { ACCOUNT_ADDRESSES, ADMINISTRATION_ADDRESSES } from '../router/accountAddresses'

const { state, principal, servesAccounts, signOut } = useAccess()
const root = ref<HTMLElement | null>(null)
const toggle = ref<HTMLElement | null>(null)
const { open, onMenuKey, onToggleKey } = useDropdownMenu(root, toggle)

const name = computed(() => principal.value?.display_name ?? principal.value?.login ?? '')
const roles = computed(() => (state.value === null ? [] : rolesHere(state.value)))
const scope = computed(() => administrationScope(state.value))

/** How many of the caller's tokens work now; read when the menu opens, so it is never stale there. */
const activeTokens = ref<number | null>(null)
watch(open, (isOpen) => {
  if (!isOpen) return
  listTokens().then(
    (tokens) => { activeTokens.value = activeTokenCount(tokens, nowInSeconds()) },
    () => { activeTokens.value = null },
  )
})
</script>

<template>
  <div
    v-if="servesAccounts && principal"
    ref="root"
    class="account"
    data-testid="account-control"
  >
    <button
      ref="toggle"
      type="button"
      class="account__toggle"
      aria-haspopup="menu"
      :aria-expanded="open"
      @click="open = !open"
      @keydown="onToggleKey"
    >
      <span
        class="account__avatar"
        aria-hidden="true"
      >{{ initialsOf(name) }}</span>
      {{ name }} ▾
    </button>
    <div
      v-if="open"
      class="account__menu"
      role="menu"
      aria-label="Your account"
      @keydown="onMenuKey"
    >
      <div class="account__who">
        <span
          class="account__avatar account__avatar--large"
          aria-hidden="true"
        >{{ initialsOf(name) }}</span>
        <span>
          <strong>{{ name }}</strong>
          <span
            v-if="principal.login && principal.login !== name"
            class="account__login"
          >{{ principal.login }}</span>
        </span>
      </div>
      <div
        class="account__roles"
        data-testid="roles-here"
      >
        <span class="account__heading">Your roles here</span>
        <span
          v-if="roles.length === 0"
          class="account__none"
        >None</span>
        <span
          v-for="held in roles"
          :key="held.key"
          class="account__role"
        >{{ held.role }}<span
          v-if="held.place"
          class="account__place"
        > · {{ held.place }}</span></span>
      </div>
      <RouterLink
        v-if="scope"
        role="menuitem"
        class="account__item account__item--admin"
        :to="ADMINISTRATION_ADDRESSES.overview"
      >
        Administration <span class="account__aside">{{ scopeLabel(scope) }}</span>
      </RouterLink>
      <hr class="account__rule">
      <RouterLink
        role="menuitem"
        class="account__item"
        :to="ACCOUNT_ADDRESSES.profile"
      >
        Your account
      </RouterLink>
      <RouterLink
        role="menuitem"
        class="account__item"
        :to="ACCOUNT_ADDRESSES.tokens"
      >
        Access tokens
        <span
          v-if="activeTokens !== null"
          class="account__aside"
        >{{ activeTokens }} active</span>
      </RouterLink>
      <RouterLink
        role="menuitem"
        class="account__item"
        :to="ACCOUNT_ADDRESSES.agent"
      >
        Connect an agent <span class="account__aside">help</span>
      </RouterLink>
      <RouterLink
        role="menuitem"
        class="account__item"
        :to="ACCOUNT_ADDRESSES.can"
      >
        What I can do here
      </RouterLink>
      <hr class="account__rule">
      <button
        type="button"
        role="menuitem"
        class="account__item"
        @click="signOut"
      >
        Sign out
      </button>
    </div>
  </div>
</template>

<style scoped>
.account { position: relative; flex-shrink: 0; }
.account__toggle {
  display: inline-flex; align-items: center; gap: 6px; font: inherit; font-size: 13px; color: var(--nav-text);
  padding: 3px 8px 3px 4px; border: none; border-radius: 16px; background: transparent; cursor: pointer;
  white-space: nowrap;
}
.account__toggle:hover, .account__toggle[aria-expanded="true"] { background: var(--nav-hover); }
.account__avatar {
  display: inline-grid; place-items: center; width: 24px; height: 24px; border-radius: 50%;
  background: var(--nav-active); color: var(--nav-text); font-size: 10px; font-weight: 700;
}
.account__avatar--large {
  width: 36px; height: 36px; font-size: 13px; background: var(--accent); color: var(--on-accent);
}
.account__menu {
  position: absolute; top: calc(100% + 6px); right: 0; z-index: 100; min-width: 280px; padding: 4px;
  display: flex; flex-direction: column; background: var(--surface); border: 1px solid var(--border-strong);
  border-radius: 8px; box-shadow: var(--shadow); color: var(--text);
}
.account__who { display: flex; gap: 10px; align-items: center; padding: 8px 10px; font-size: 13px; }
.account__who strong { display: block; }
.account__login { display: block; font-size: 12px; color: var(--muted); }
.account__roles { display: flex; flex-wrap: wrap; gap: 4px; padding: 0 10px 8px; }
.account__heading {
  flex-basis: 100%; font-size: 10px; font-weight: 600; letter-spacing: .05em; text-transform: uppercase;
  color: var(--muted);
}
.account__role {
  font-size: 12px; padding: 1px 8px; border-radius: 10px; color: var(--accent);
  background: var(--accent-soft); border: 1px solid var(--accent-border);
}
.account__place { color: var(--muted); }
.account__none { font-size: 12px; color: var(--muted); }
.account__item {
  display: flex; justify-content: space-between; gap: 12px; padding: 6px 10px; border: none;
  border-radius: 4px; background: none; color: var(--text); font: inherit; font-size: 13px; text-align: left;
  cursor: pointer; white-space: nowrap;
}
.account__item:hover, .account__item:focus-visible { background: var(--hover); text-decoration: none; }
.account__item--admin { color: var(--accent); font-weight: 600; box-shadow: inset 3px 0 0 var(--accent); }
.account__aside { font-size: 12px; font-weight: 400; color: var(--muted); }
.account__rule { width: 100%; border: 0; border-top: 1px solid var(--hair); margin: 4px 0; }
</style>
