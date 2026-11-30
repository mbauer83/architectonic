<script setup lang="ts">
/**
 * Deployment › System administrators: who they are, *Add system administrator…*, and a removal on each row
 * — *Remove system administrator role* for another, *Remove my system administrator role* for oneself.
 * One's own removal is offered only while another active system administrator remains; otherwise the
 * button is disabled and one line says why.
 */
import { computed, inject, onMounted, ref } from 'vue'
import { AccessRefused } from '../../../adapters/http/accessClient'
import { listAccounts } from '../../../adapters/http/adminAccessClient'
import type { Account } from '../../../domain/schemas/accessAdministration'
import { activeAdministrator } from '../../../domain/accessRoles'
import { nowInSeconds } from '../../../domain/posixTime'
import { useAccess } from '../../composables/useAccess'
import { useAdministrationNames } from '../../composables/useAdministrationNames'
import { toastKey } from '../../keys'
import ConfirmDialog from '../../components/ConfirmDialog.vue'
import SystemAdministratorDialog from '../../components/administration/SystemAdministratorDialog.vue'

const { principal } = useAccess()
const toast = inject(toastKey, () => undefined)
const names = useAdministrationNames()
const accounts = ref<readonly Account[]>([])
const failure = ref<string | null>(null)
const choosing = ref(false)
const candidate = ref('')
const changing = ref<{ account: Account, change: 'give' | 'take' } | null>(null)

const now = nowInSeconds()
const administrators = computed(() => accounts.value.filter((account) => account.system_administrator))
const others = computed(() => administrators.value.filter((account) => account.id !== principal.value?.id))
const anotherActive = computed(() => others.value.some((account) => activeAdministrator(account, now)))
const candidates = computed(() => accounts.value.filter((account) => !account.system_administrator && account.state === 'active'))
const label = (account: Account): string => account.display_name ?? account.login ?? account.id

const load = async (): Promise<void> => {
  try {
    accounts.value = await listAccounts()
  } catch (error) {
    failure.value = error instanceof AccessRefused ? error.message : 'The server could not be reached.'
  }
}
const give = (): void => {
  const account = candidates.value.find((each) => each.id === candidate.value)
  choosing.value = false
  if (account !== undefined) changing.value = { account, change: 'give' }
}
const done = async (): Promise<void> => {
  const what = changing.value
  changing.value = null
  toast(what?.change === 'give' ? `${label(what.account)} is a system administrator.` : 'System administrator role removed.')
  await load()
}

onMounted(async () => { await Promise.all([names.load(), load()]) })
</script>

<template>
  <div class="admins">
    <div class="actions admins__head">
      <h1 class="page-title">
        System administrators
      </h1>
      <button
        type="button"
        class="btn btn--primary"
        @click="candidate = candidates[0]?.id ?? ''; choosing = true"
      >
        Add system administrator…
      </button>
    </div>
    <p class="page-lead">
      They reach everything in every engagement and administer the deployment. At least one stays active.
    </p>
    <p
      v-if="failure"
      class="notice notice--danger"
      role="alert"
    >
      {{ failure }}
    </p>
    <ul
      class="card admins__list"
      data-testid="system-administrators"
    >
      <li
        v-for="account in administrators"
        :key="account.id"
      >
        <span>
          <strong>{{ label(account) }}</strong>
          <span class="muted"> · {{ account.email ?? account.login }}
            {{ activeAdministrator(account, now) ? '' : ` · ${account.state === 'active' ? 'ended' : account.state}` }}</span>
        </span>
        <span class="admins__act">
          <button
            type="button"
            class="btn btn--small btn--danger"
            :disabled="account.id === principal?.id && !anotherActive"
            @click="changing = { account, change: 'take' }"
          >
            {{ account.id === principal?.id ? 'Remove my system administrator role' : 'Remove system administrator role' }}
          </button>
          <span
            v-if="account.id === principal?.id && !anotherActive"
            class="admins__why"
            data-testid="last-administrator"
          >You are the only active system administrator; add another first.</span>
        </span>
      </li>
    </ul>
    <ConfirmDialog
      v-if="choosing"
      title="Add a system administrator"
      confirm-label="Next"
      :blocked="candidate === ''"
      @cancel="choosing = false"
      @confirm="give"
    >
      <label class="field">
        <span>Account</span>
        <select v-model="candidate">
          <option
            v-for="account in candidates"
            :key="account.id"
            :value="account.id"
          >
            {{ label(account) }} — {{ account.email ?? account.login }}
          </option>
        </select>
      </label>
    </ConfirmDialog>
    <SystemAdministratorDialog
      v-if="changing"
      :account="changing.account"
      :change="changing.change"
      :own="changing.account.id === principal?.id"
      :name-of="names.nameOf"
      @cancel="changing = null"
      @done="done"
    />
  </div>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.admins { display: flex; flex-direction: column; gap: 10px; max-width: 900px; }
.admins__head { justify-content: space-between; }
.admins__list { list-style: none; margin: 0; padding: 0; }
.admins__list li {
  display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 10px 16px; font-size: 13px;
  border-bottom: 1px solid var(--hair);
}
.admins__list li:last-child { border-bottom: 0; }
.admins__act { display: flex; flex-direction: column; align-items: flex-end; gap: 4px; }
.admins__why { font-size: 12px; color: var(--muted); }
</style>
