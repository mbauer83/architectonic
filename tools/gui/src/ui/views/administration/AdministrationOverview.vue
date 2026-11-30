<script setup lang="ts">
/**
 * The administration overview: what needs attention first — one line and one link each, or *Nothing.* —
 * and then, for a system administrator, the deployment as it stands. Composed here from the lists the
 * caller may read; a list they may not read is left out, never shown as empty.
 */
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import {
  listAccountNames, listAccounts, listAllTokens, listGroups, readDeployment,
} from '../../../adapters/http/adminAccessClient'
import { readPolicySet } from '../../../adapters/http/policyClient'
import type { Account, DeploymentAccess, OwnedToken, PolicySet } from '../../../domain/schemas/accessAdministration'
import { administrationScope } from '../../../domain/accessRoles'
import { needsAttention, type AttentionItem, type AttentionSources } from '../../../domain/administrationAttention'
import { nowInSeconds } from '../../../domain/posixTime'
import { useAccess } from '../../composables/useAccess'
import { ADMINISTRATION_ADDRESSES } from '../../router/accountAddresses'

const { state } = useAccess()
const scope = computed(() => administrationScope(state.value))
const deploymentWide = computed(() => scope.value?.kind === 'deployment')

const items = ref<readonly AttentionItem[] | null>(null)
const deployment = ref<DeploymentAccess | null>(null)
const accounts = ref<readonly Account[]>([])

/** The value a read settled with, or undefined where it was refused or failed. */
const settled = <T>(result: PromiseSettledResult<T>): T | undefined =>
  result.status === 'fulfilled' ? result.value : undefined

const unread = <T>(): Promise<T | undefined> => Promise.resolve(undefined)

onMounted(async () => {
  const wide = deploymentWide.value
  const [policySet, tokens, everyAccount, groups, names, settings] = await Promise.allSettled([
    wide ? readPolicySet() : unread<PolicySet>(), wide ? listAllTokens() : unread<readonly OwnedToken[]>(),
    wide ? listAccounts() : unread<readonly Account[]>(), listGroups(), listAccountNames(),
    wide ? readDeployment() : unread<DeploymentAccess>(),
  ])
  const sources: AttentionSources = {
    now: nowInSeconds(), policySet: settled(policySet), tokens: settled(tokens), accounts: settled(everyAccount),
    groups: settled(groups), names: settled(names),
  }
  items.value = needsAttention(sources)
  accounts.value = sources.accounts ?? []
  deployment.value = settled(settings) ?? null
})

const administrators = computed(() => accounts.value
  .filter((account) => account.system_administrator && account.state === 'active')
  .map((account) => account.display_name ?? account.login ?? account.id).join(', '))
const signIn = computed(() => {
  const settings = deployment.value
  if (settings === null) return ''
  return [
    settings.password_login === 'everyone' ? 'Passwords.' : 'Passwords for break-glass accounts only.',
    settings.sso ? `Identity provider: ${settings.sso.label}.` : 'No identity provider.',
    settings.mail_configured ? 'E-mail on.' : 'No e-mail.',
  ].join(' ')
})
</script>

<template>
  <div class="overview">
    <div class="actions overview__head">
      <h1 class="page-title">
        Overview
      </h1>
      <RouterLink
        v-if="deploymentWide"
        class="btn"
        :to="ADMINISTRATION_ADDRESSES.accounts"
      >
        Accounts
      </RouterLink>
    </div>
    <h2 class="section-title">
      Needs attention
    </h2>
    <ul
      class="card overview__list"
      data-testid="needs-attention"
    >
      <li v-if="items === null">
        …
      </li>
      <li v-else-if="items.length === 0">
        Nothing.
      </li>
      <li
        v-for="item in items ?? []"
        :key="item.key"
      >
        <span><span class="overview__mark">!</span> {{ item.text }}</span>
        <RouterLink :to="ADMINISTRATION_ADDRESSES[item.target]">
          {{ item.linkLabel }}
        </RouterLink>
      </li>
    </ul>
    <template v-if="deploymentWide && deployment">
      <h2 class="section-title">
        This deployment
      </h2>
      <dl
        class="card facts overview__facts"
        data-testid="this-deployment"
      >
        <dt>Connection</dt>
        <dd>
          <strong v-if="deployment.transport === 'http'">Not encrypted (HTTP).</strong>
          <span v-else>Encrypted (HTTPS).</span>
          {{ deployment.public_origin ?? '' }}
        </dd>
        <dt>Your address, as seen</dt>
        <dd><code>{{ state?.client_address ?? 'unknown' }}</code></dd>
        <dt>Sign-in</dt>
        <dd>{{ signIn }}</dd>
        <dt>System administrators</dt>
        <dd>{{ administrators || 'none active' }}</dd>
        <dt>Engagements</dt>
        <dd>{{ state?.engagements.join(', ') }}</dd>
      </dl>
    </template>
  </div>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.overview { max-width: 980px; }
.overview__head { justify-content: space-between; }
.overview__list { list-style: none; margin: 0; padding: 0; }
.overview__list li {
  display: flex; justify-content: space-between; gap: 16px; padding: 10px 16px; font-size: 13px;
  border-bottom: 1px solid var(--hair);
}
.overview__list li:last-child { border-bottom: 0; }
.overview__mark { color: var(--warn); font-weight: 700; margin-right: 6px; }
.overview__facts { padding: 14px 16px; }
.overview__facts strong { color: var(--warn-text); }
</style>
