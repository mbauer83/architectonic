<script setup lang="ts">
/**
 * The apps anyone allowed to act for them, one row per app with whoever allowed it. *Disconnect for
 * everyone* ends what every one of them allowed it; to be used again, it must be allowed again.
 */
import { computed, inject, onMounted, ref } from 'vue'
import { AccessRefused } from '../../../adapters/http/accessClient'
import { endAnyClientGrant, listAllClientGrants } from '../../../adapters/http/adminAccessClient'
import type { AnyClientGrant } from '../../../domain/schemas/accessAdministration'
import { shownDay } from '../../../domain/posixTime'
import { toastKey } from '../../keys'
import ConfirmDialog from '../../components/ConfirmDialog.vue'
import ClientGrantSteps from '../../components/ClientGrantSteps.vue'

interface App {
  readonly clientId: string
  readonly name: string
  readonly grants: readonly AnyClientGrant[]
}

const toast = inject(toastKey, () => undefined)
const grants = ref<readonly AnyClientGrant[] | null>(null)
const failure = ref<string | null>(null)
const disconnecting = ref<App | null>(null)

const apps = computed<readonly App[]>(() => {
  const byClient = new Map<string, AnyClientGrant[]>()
  for (const grant of grants.value ?? []) byClient.set(grant.client_id, [...(byClient.get(grant.client_id) ?? []), grant])
  return [...byClient.entries()].map(([clientId, held]) => ({ clientId, name: held[0]?.client_name ?? clientId, grants: held }))
})
const who = (app: App): string => app.grants.map((grant) => grant.account_login ?? 'a removed account').join(', ')

const load = async (): Promise<void> => {
  try {
    grants.value = await listAllClientGrants()
  } catch (error) {
    failure.value = error instanceof AccessRefused ? error.message : 'The server could not be reached.'
  }
}
const disconnect = async (): Promise<void> => {
  const app = disconnecting.value
  disconnecting.value = null
  if (app === null) return
  await Promise.allSettled(app.grants.map((grant) => endAnyClientGrant(grant.id)))
  toast(`${app.name} is disconnected for everyone.`)
  await load()
}

onMounted(load)
</script>

<template>
  <div class="apps-admin">
    <h1 class="page-title">
      Connected apps
    </h1>
    <ClientGrantSteps />
    <p
      v-if="failure"
      class="notice notice--danger"
      role="alert"
    >
      {{ failure }}
    </p>
    <p
      v-if="grants?.length === 0"
      class="page-lead"
    >
      No apps yet.
    </p>
    <ul
      v-else-if="grants"
      class="card apps-admin__list"
      data-testid="connected-apps-admin"
    >
      <li
        v-for="app in apps"
        :key="app.clientId"
      >
        <span>
          <strong>{{ app.name }}</strong>
          <span class="muted"> · allowed by {{ who(app) }} · last until
            {{ shownDay(Math.max(...app.grants.map((grant) => grant.usable_until))) }}</span>
          <code class="apps-admin__id">{{ app.clientId }}</code>
        </span>
        <button
          type="button"
          class="btn btn--small btn--danger"
          @click="disconnecting = app"
        >
          Disconnect for everyone
        </button>
      </li>
    </ul>
    <ConfirmDialog
      v-if="disconnecting"
      :title="`Disconnect ${disconnecting.name} for everyone?`"
      confirm-label="Disconnect for everyone"
      destructive
      @cancel="disconnecting = null"
      @confirm="disconnect"
    >
      <p>
        What {{ disconnecting.grants.length }} {{ disconnecting.grants.length === 1 ? 'person' : 'people' }} allowed it
        ends now. Each must allow it again to use it.
      </p>
    </ConfirmDialog>
  </div>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.apps-admin { display: flex; flex-direction: column; gap: 10px; max-width: 980px; }
.apps-admin__list { list-style: none; margin: 0; padding: 0; }
.apps-admin__list li {
  display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 10px 16px;
  font-size: 13px; border-bottom: 1px solid var(--hair);
}
.apps-admin__list li:last-child { border-bottom: 0; }
.apps-admin__id { display: block; font-size: 11px; color: var(--muted); }
</style>
