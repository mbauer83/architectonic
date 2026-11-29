<script setup lang="ts">
/**
 * The apps you allowed to act as you. Nobody registers an app: it names itself when it asks, you allow
 * it on the consent page, and it is listed here until you disconnect it.
 */
import { onMounted, ref } from 'vue'
import { AccessRefused, endClientGrant, listClientGrants } from '../../../adapters/http/accessClient'
import type { ClientGrant } from '../../../domain/schemas/access'
import { shownDay } from '../../../domain/posixTime'
import ConfirmDialog from '../../components/ConfirmDialog.vue'
import ClientGrantSteps from '../../components/ClientGrantSteps.vue'

const grants = ref<readonly ClientGrant[] | null>(null)
const failure = ref<string | null>(null)
const disconnecting = ref<ClientGrant | null>(null)

const load = async (): Promise<void> => {
  try {
    grants.value = await listClientGrants()
  } catch (error) {
    failure.value = error instanceof AccessRefused ? error.message : 'The server could not be reached.'
  }
}

const disconnect = async (): Promise<void> => {
  const grant = disconnecting.value
  disconnecting.value = null
  if (grant === null) return
  try {
    await endClientGrant(grant.id)
  } catch (error) {
    failure.value = error instanceof AccessRefused ? error.message : 'The server could not be reached.'
  }
  await load()
}

onMounted(load)
</script>

<template>
  <section data-testid="connected-apps">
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
      class="card apps"
    >
      <li
        v-for="grant in grants"
        :key="grant.id"
        class="apps__row"
      >
        <span>
          <strong>{{ grant.client_name }}</strong>
          <span class="muted"> · {{ grant.scopes.join(', ') }} · allowed {{ shownDay(grant.approved_at) }}
            · until {{ shownDay(grant.usable_until) }}</span>
          <code class="apps__id">{{ grant.client_id }}</code>
        </span>
        <button
          type="button"
          class="btn btn--small"
          @click="disconnecting = grant"
        >
          Disconnect
        </button>
      </li>
    </ul>
    <ConfirmDialog
      v-if="disconnecting"
      :title="`Disconnect ${disconnecting.client_name}?`"
      confirm-label="Disconnect"
      destructive
      @cancel="disconnecting = null"
      @confirm="disconnect"
    >
      <p>It can no longer act as you. To use it again, allow it again when it asks.</p>
    </ConfirmDialog>
  </section>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.apps { list-style: none; margin: 0; padding: 0; max-width: 820px; }
.apps__row {
  display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 10px 16px;
  font-size: 13px; border-bottom: 1px solid var(--hair);
}
.apps__row:last-child { border-bottom: 0; }
.apps__id { display: block; font-size: 11px; color: var(--muted); }
</style>
