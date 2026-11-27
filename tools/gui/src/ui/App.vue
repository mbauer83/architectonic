<script setup lang="ts">
/**
 * The application: its shell for a reader the backend admits, and the bare login page for one it does not.
 *
 * The shell — navigation, repository status, the event stream — asks the backend about the model as soon
 * as it mounts. Behind a login every one of those requests is refused, so mounting it for a reader who
 * has not logged in would show nothing but those refusals. Until the access state has answered, nothing
 * is mounted: which of the two this reader gets is not known yet. If it cannot be read at all, the shell
 * is mounted and says what it cannot reach.
 */
import { RouterView } from 'vue-router'
import { computed } from 'vue'
import AppShell from './AppShell.vue'
import AccessBar from './components/AccessBar.vue'
import { mustLogIn, useAccess } from './composables/useAccess'

const { state, unreadable } = useAccess()
const awaitingLogin = computed(() => state.value !== null && mustLogIn(state.value))
</script>

<template>
  <!-- Unreadable: mount the shell, which reports an unreachable backend in its own words. -->
  <template v-if="state === null && !unreadable" />
  <template v-else-if="awaitingLogin">
    <AccessBar />
    <main class="main">
      <RouterView />
    </main>
  </template>
  <AppShell v-else />
</template>

<style>
*, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
body { font-family: system-ui, -apple-system, sans-serif; font-size: 14px; line-height: 1.5; color: var(--text); background: var(--bg); }
a { color: var(--accent); text-decoration: none; }
a:hover { text-decoration: underline; }
pre, code { font-family: 'Cascadia Code', 'Fira Code', monospace; font-size: 13px; }
</style>

<style scoped>
.main { max-width: 1200px; margin: 0 auto; padding: 24px; }
</style>
