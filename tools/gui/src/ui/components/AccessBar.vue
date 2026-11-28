<script setup lang="ts">
/**
 * Who is logged in and how the connection is carried, on every page of a deployment that serves accounts.
 *
 * The transport is stated whenever it is plain HTTP, not only on the login page: a reader who has been
 * working for an hour should still see that what they read and type is not encrypted. A single-user
 * installation shows nothing here.
 */
import { useAccess } from '../composables/useAccess'

const { servesAccounts, unencrypted, principal, notices, signOut, dismissNotices } = useAccess()
</script>

<template>
  <div
    v-if="servesAccounts"
    class="access-bar"
  >
    <output
      v-if="unencrypted"
      class="access-transport"
      data-testid="transport-state"
    >
      <strong>Not encrypted (HTTP)</strong> — this deployment runs without TLS.
    </output>
    <span
      v-if="principal"
      class="access-who"
    >
      {{ principal.display_name ?? principal.login }}
      <RouterLink to="/access/tokens">Access tokens</RouterLink>
      <RouterLink
        v-if="principal.credential === 'session'"
        to="/access/password"
      >Change password</RouterLink>
      <button
        type="button"
        class="access-logout"
        @click="signOut"
      >
        Log out
      </button>
    </span>
  </div>
  <output
    v-for="notice in notices"
    :key="`${notice.kind}-${notice.at}`"
    class="access-notice"
    data-testid="owner-notice"
  >
    {{ notice.detail }}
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
  display: flex; justify-content: space-between; align-items: center; gap: 16px;
  padding: 4px 24px; font-size: 12px; border-bottom: 1px solid var(--border); background: var(--soft);
}
.access-transport { color: #b45309; }
.access-transport strong { font-weight: 700; }
.access-who { display: flex; gap: 12px; align-items: center; margin-left: auto; color: var(--text-2); }
.access-logout { font-size: 12px; padding: 2px 8px; cursor: pointer; }
.access-notice {
  display: flex; justify-content: space-between; gap: 16px; padding: 7px 24px; font-size: 13px;
  background: #1e3a5f; color: #bfdbfe; border-bottom: 2px solid #3b82f6;
}
</style>
