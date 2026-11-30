<script setup lang="ts">
/**
 * Deployment › Sign-in and network: transport, public origin, the address the server sees, networks,
 * session periods, password sign-in, the identity provider and its clock, e-mail, MCP sign-in for apps —
 * each row naming the setting that decides it. Read only: these are the server's configuration.
 */
import { computed, onMounted, ref } from 'vue'
import { AccessRefused } from '../../../adapters/http/accessClient'
import { readDeployment } from '../../../adapters/http/adminAccessClient'
import type { DeploymentAccess } from '../../../domain/schemas/accessAdministration'
import { deploymentFacts } from '../../../domain/deploymentFacts'
import { useAccess } from '../../composables/useAccess'

const { state } = useAccess()
const settings = ref<DeploymentAccess | null>(null)
const failure = ref<string | null>(null)
const facts = computed(() => (settings.value === null ? [] : deploymentFacts(settings.value, state.value?.client_address ?? null)))

onMounted(async () => {
  try {
    settings.value = await readDeployment()
  } catch (error) {
    failure.value = error instanceof AccessRefused ? error.message : 'The server could not be reached.'
  }
})
</script>

<template>
  <div class="sign-in">
    <h1 class="page-title">
      Sign-in and network
    </h1>
    <p class="page-lead">
      As the server's settings file says. Changing one is a change to that file and a restart.
    </p>
    <p
      v-if="failure"
      class="notice notice--danger"
      role="alert"
    >
      {{ failure }}
    </p>
    <table
      v-if="settings"
      class="card sign-in__table"
      data-testid="sign-in-settings"
    >
      <tbody>
        <tr
          v-for="fact in facts"
          :key="fact.label"
        >
          <th scope="row">
            {{ fact.label }}
          </th>
          <td>{{ fact.value }}</td>
          <td><code>{{ fact.setting }}</code></td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.sign-in { max-width: 1000px; display: flex; flex-direction: column; gap: 10px; }
.sign-in__table { width: 100%; border-collapse: collapse; font-size: 13px; padding: 0; }
.sign-in__table th, .sign-in__table td { text-align: left; padding: 9px 14px; border-bottom: 1px solid var(--hair); }
.sign-in__table th { color: var(--muted); font-weight: 400; white-space: nowrap; }
.sign-in__table td:last-child { color: var(--muted); font-size: 12px; }
</style>
