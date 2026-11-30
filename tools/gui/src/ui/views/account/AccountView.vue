<script setup lang="ts">
/**
 * Your account: one tab per need, each at its own address under `/account`, so a link from anywhere —
 * the account menu, a refusal, a notice — opens the tab it means.
 *
 * Connected apps is listed only over HTTPS: an app signs in through the consent page, which a deployment
 * served over plain HTTP does not offer.
 */
import { computed } from 'vue'
import { RouterLink, RouterView } from 'vue-router'
import { useAccess } from '../../composables/useAccess'
import { ACCOUNT_ADDRESSES } from '../../router/accountAddresses'

const { state, principal } = useAccess()
const overHttps = computed(() => state.value?.transport === 'https')

const tabs = computed(() => [
  { label: 'Profile', to: ACCOUNT_ADDRESSES.profile },
  { label: 'Password', to: ACCOUNT_ADDRESSES.password },
  { label: 'Sessions', to: ACCOUNT_ADDRESSES.sessions },
  { label: 'Access tokens', to: ACCOUNT_ADDRESSES.tokens },
  ...(overHttps.value ? [{ label: 'Connected apps', to: ACCOUNT_ADDRESSES.apps }] : []),
  { label: 'Connect an agent', to: ACCOUNT_ADDRESSES.agent },
  { label: 'What I can do here', to: ACCOUNT_ADDRESSES.can },
])
</script>

<template>
  <div class="account">
    <h1 class="page-title">
      Your account
    </h1>
    <p
      v-if="principal"
      class="page-lead"
    >
      {{ [principal.display_name, principal.login].filter(Boolean).join(' · ') }}
    </p>
    <nav
      class="tabs"
      aria-label="Your account"
    >
      <RouterLink
        v-for="tab in tabs"
        :key="tab.to"
        class="tab"
        :to="tab.to"
        exact-active-class="tab--current"
      >
        {{ tab.label }}
      </RouterLink>
    </nav>
    <RouterView />
  </div>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.account { max-width: 1100px; }
.tabs { display: flex; flex-wrap: wrap; gap: 2px; border-bottom: 1px solid var(--border); margin: 0 0 20px; }
.tab {
  padding: 8px 12px; font-size: 13px; color: var(--text-2); border-bottom: 2px solid transparent;
  margin-bottom: -1px;
}
.tab:hover { color: var(--text); text-decoration: none; }
.tab--current { color: var(--text); font-weight: 600; border-bottom-color: var(--accent); }
</style>
