<script setup lang="ts">
/**
 * How the connection is carried, on every page of a deployment that serves accounts, and the notices
 * left for system administrators.
 *
 * The transport is stated whenever it is plain HTTP, not only on the sign-in page: a reader who has been
 * working for an hour should still see that what they read and type is not encrypted. Who is signed in
 * is the account control's (`AccountMenu.vue`). A single-user installation shows nothing here.
 *
 * Each notice is one line with one link to the page that resolves it.
 */
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import { useAccess } from '../composables/useAccess'
import { ADMINISTRATION_ADDRESSES } from '../router/accountAddresses'

const { servesAccounts, unencrypted, notices, dismissNotices } = useAccess()

/** Where each kind of notice is resolved: activating the policies again, reading the log entry, or the roles
 *  a system administrator gave themselves. */
const RESOLVED_AT: Readonly<Record<string, { readonly label: string, readonly to: string }>> = {
  'policy-set': { label: 'Policies', to: ADMINISTRATION_ADDRESSES.policies },
  'administrator-recovered': { label: 'Decision log', to: ADMINISTRATION_ADDRESSES.log },
  restored: { label: 'Decision log', to: ADMINISTRATION_ADDRESSES.log },
  'self-clearance': { label: 'Roles', to: ADMINISTRATION_ADDRESSES.roles },
}
const shown = computed(() => notices.value.map((notice) => ({ notice, link: RESOLVED_AT[notice.kind] ?? null })))
</script>

<template>
  <div
    v-if="servesAccounts && unencrypted"
    class="access-bar"
  >
    <output
      class="access-transport"
      data-testid="transport-state"
    >
      <strong>Not encrypted (HTTP)</strong> — this deployment runs without TLS.
    </output>
  </div>
  <output
    v-for="{ notice, link } in shown"
    :key="`${notice.kind}-${notice.at}`"
    class="access-notice"
    data-testid="owner-notice"
  >
    <span>
      {{ notice.detail }}
      <RouterLink
        v-if="link"
        :to="link.to"
      >{{ link.label }}</RouterLink>
    </span>
    <button
      type="button"
      @click="dismissNotices"
    >
      Dismiss
    </button>
  </output>
</template>

<style scoped>
.access-bar {
  display: flex; align-items: center; gap: 16px;
  padding: 4px 24px; font-size: 12px; border-bottom: 1px solid var(--border); background: var(--soft);
}
.access-transport { color: var(--warn-text); }
.access-transport strong { font-weight: 700; }
.access-notice {
  display: flex; justify-content: space-between; gap: 16px; padding: 7px 24px; font-size: 13px;
  background: #1e3a5f; color: #bfdbfe; border-bottom: 2px solid #3b82f6;
}
.access-notice a { color: #93c5fd; margin-left: 6px; }
</style>
