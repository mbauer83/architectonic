<script setup lang="ts">
/**
 * Accounts: searched by name and address, narrowed by state, sign-in, system administrators and an end
 * within fourteen days. Choosing rows shows the bulk bar — each act one batch, previewed; a row opens the
 * account's panel beside the list.
 */
import { computed, inject, onMounted, ref, watch } from 'vue'
import { refusalMessage } from '../../../adapters/http/accessClient'
import {
  listAccounts, listRoles, readDeployment, type AccountFilter, type IdentityChange,
} from '../../../adapters/http/adminAccessClient'
import type { Account, Role } from '../../../domain/schemas/accessAdministration'
import { engagementOf, initialsOf } from '../../../domain/accessRoles'
import { rolePlaces } from '../../../domain/rolePlaces'
import { ATTENTION_DAYS } from '../../../domain/administrationAttention'
import { useAccess } from '../../composables/useAccess'
import { useAdministrationNames } from '../../composables/useAdministrationNames'
import { createDebouncer } from '../../lib/debounce'
import { toastKey } from '../../keys'
import DataTable from '../../components/DataTable.vue'
import AccountPanel from '../../components/administration/AccountPanel.vue'
import AddressConflictMarker from '../../components/administration/AddressConflictMarker.vue'
import NewAccountDialog from '../../components/administration/NewAccountDialog.vue'
import GiveRolesDialog from '../../components/administration/GiveRolesDialog.vue'
import AddToGroupDialog from '../../components/administration/AddToGroupDialog.vue'
import PreviewedChangeDialog from '../../components/administration/PreviewedChangeDialog.vue'

const { state } = useAccess()
const toast = inject(toastKey, () => undefined)
const names = useAdministrationNames()
const accounts = ref<readonly Account[]>([])
const roles = ref<readonly Role[]>([])
/** Whether the deployment lets an administrator give a new account its first password. */
const initialPasswordAllowed = ref(false)
const failure = ref<string | null>(null)
const q = ref('')
const stateFilter = ref<'' | 'active' | 'disabled'>('')
const origin = ref<'' | 'local' | 'provider'>('')
const who = ref<'' | 'administrators' | 'ending'>('')
const chosen = ref<ReadonlySet<string>>(new Set())
const openId = ref<string | null>(null)
type Act = 'new' | 'roles' | 'group' | 'disable' | 'enable' | null
const act = ref<Act>(null)

const here = computed(() => (state.value === null ? null : engagementOf(state.value)))
const places = computed(() => rolePlaces(state.value))
const shown = computed(() =>
  accounts.value.filter((account) => who.value !== 'administrators' || account.system_administrator))
const opened = computed(() => accounts.value.find((account) => account.id === openId.value) ?? null)
const chosenIds = computed(() => [...chosen.value])
const COLUMNS = [
  { key: 'choose', label: '', minWidth: '28px' }, { key: 'name', label: 'Name' },
  { key: 'origin', label: 'Account' }, { key: 'state', label: 'State' },
]

const filter = (): AccountFilter => ({
  q: q.value.trim() || undefined, state: stateFilter.value || undefined, sign_in: origin.value || undefined,
  ending_within_days: who.value === 'ending' ? ATTENTION_DAYS : undefined,
})
const load = async (): Promise<void> => {
  try {
    accounts.value = await listAccounts(filter())
  } catch (error) {
    failure.value = refusalMessage(error)
  }
}
const later = createDebouncer(250)
watch(q, () => later(() => { void load() }))
watch([stateFilter, origin, who], () => { void load() })

const choose = (id: string, on: boolean): void => {
  const next = new Set(chosen.value)
  if (on) next.add(id)
  else next.delete(id)
  chosen.value = next
}
const stateChanges = (kind: 'disable_account' | 'enable_account'): IdentityChange[] =>
  chosenIds.value.map((accountId) => ({ kind, account_id: accountId }))
const done = async (made: number): Promise<void> => {
  act.value = null
  toast(`${made} ${made === 1 ? 'change' : 'changes'} made.`)
  chosen.value = new Set()
  await Promise.all([load(), names.load()])
}
const label = (account: Account): string =>
  account.state === 'purged' ? 'Removed account' : (account.display_name ?? account.login ?? account.id)

onMounted(async () => {
  const [, everyRole, settings] = await Promise.all([
    names.load(), listRoles().catch(() => []), readDeployment().catch(() => null), load(),
  ])
  roles.value = everyRole
  initialPasswordAllowed.value = settings?.initial_password_allowed ?? false
})
</script>

<template>
  <div class="accounts">
    <div class="actions accounts__head">
      <h1 class="page-title">
        Accounts
      </h1>
      <button
        type="button"
        class="btn btn--primary"
        @click="act = 'new'"
      >
        New account
      </button>
    </div>
    <div class="actions accounts__filters">
      <input
        v-model="q"
        class="input accounts__search"
        type="search"
        placeholder="Name or e-mail"
        aria-label="Name or e-mail"
      >
      <select
        v-model="stateFilter"
        class="input"
        aria-label="State"
      >
        <option value="">
          Any state
        </option>
        <option value="active">
          Active
        </option>
        <option value="disabled">
          Disabled
        </option>
      </select>
      <select
        v-model="origin"
        class="input"
        aria-label="Account"
      >
        <option value="">
          Any account
        </option>
        <option value="local">
          Local
        </option>
        <option value="provider">
          From the identity provider
        </option>
      </select>
      <select
        v-model="who"
        class="input"
        aria-label="Who"
      >
        <option value="">
          Everyone
        </option>
        <option value="administrators">
          System administrators
        </option>
        <option value="ending">
          Ending within {{ ATTENTION_DAYS }} days
        </option>
      </select>
    </div>
    <p
      v-if="failure"
      class="notice notice--danger"
      role="alert"
    >
      {{ failure }}
    </p>
    <div
      v-if="chosen.size > 0"
      class="actions accounts__bulk"
      data-testid="bulk-bar"
    >
      <strong>{{ chosen.size }} chosen</strong>
      <button
        type="button"
        class="btn btn--small"
        @click="act = 'group'"
      >
        Add to group
      </button>
      <button
        type="button"
        class="btn btn--small"
        @click="act = 'roles'"
      >
        Give roles…
      </button>
      <button
        type="button"
        class="btn btn--small"
        @click="act = 'disable'"
      >
        Disable
      </button>
      <button
        type="button"
        class="btn btn--small"
        @click="act = 'enable'"
      >
        Enable
      </button>
    </div>
    <div class="accounts__body">
      <div class="card accounts__table">
        <DataTable
          :columns="COLUMNS"
          :rows="shown"
          row-key="id"
          selectable
          :selected-key="openId"
          empty-message="No account matches."
          @row-click="(id) => { openId = id }"
        >
          <template #choose="{ row }">
            <input
              type="checkbox"
              :aria-label="`Choose ${label(row)}`"
              :checked="chosen.has(row.id)"
              @click.stop
              @change="choose(row.id, ($event.target as HTMLInputElement).checked)"
            >
          </template>
          <template #name="{ row }">
            <span class="accounts__who">
              <span class="accounts__avatar">{{ initialsOf(label(row)) }}</span>
              <span>
                {{ label(row) }}<span class="accounts__mail">{{ row.email ?? row.login }}</span>
                <AddressConflictMarker
                  v-if="row.address_conflict"
                  :conflict="row.address_conflict"
                />
              </span>
            </span>
          </template>
          <template #origin="{ row }">
            {{ row.origin === 'local' ? 'local' : row.provider ?? 'identity provider' }}
            <span
              v-if="row.system_administrator"
              class="chip"
            >System administrator</span>
          </template>
        </DataTable>
      </div>
      <AccountPanel
        v-if="opened"
        :account="opened"
        :here="here"
        :roles="roles"
        :places="places"
        :groups="names.groups.value"
        :name-of="names.nameOf"
        @changed="load"
        @close="openId = null"
      />
    </div>
    <NewAccountDialog
      v-if="act === 'new'"
      :roles="roles"
      :places="places"
      :groups="names.groups.value"
      :initial-password-allowed="initialPasswordAllowed"
      :name-of="names.nameOf"
      @made="load"
      @close="act = null"
    />
    <GiveRolesDialog
      v-if="act === 'roles'"
      :subjects="chosenIds.map((id) => ({ kind: 'account' as const, id }))"
      :roles="roles"
      :places="places"
      :name-of="names.nameOf"
      @cancel="act = null"
      @done="done"
    />
    <AddToGroupDialog
      v-if="act === 'group'"
      :account-ids="chosenIds"
      :groups="names.groups.value"
      :name-of="names.nameOf"
      @cancel="act = null"
      @done="done"
    />
    <PreviewedChangeDialog
      v-if="act === 'disable' || act === 'enable'"
      :title="`${act === 'disable' ? 'Disable' : 'Enable'} ${chosen.size}`
        + ` ${chosen.size === 1 ? 'account' : 'accounts'}?`"
      :confirm-label="act === 'disable' ? 'Disable' : 'Enable'"
      :destructive="act === 'disable'"
      :changes="stateChanges(act === 'disable' ? 'disable_account' : 'enable_account')"
      :name-of="names.nameOf"
      @cancel="act = null"
      @done="done"
    />
  </div>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.accounts__head { justify-content: space-between; }
.accounts__filters { margin: 8px 0 12px; }
.accounts__search { min-width: 260px; }
.accounts__bulk {
  padding: 8px 12px; margin-bottom: 8px; background: var(--accent-soft); border-radius: 6px; font-size: 13px;
}
.accounts__body {
  display: grid; grid-template-columns: minmax(0, 1fr) minmax(320px, 420px); gap: 16px; align-items: start;
}
.accounts__table { padding: 0; overflow: hidden; }
.accounts__who { display: flex; gap: 8px; align-items: center; }
.accounts__avatar {
  display: grid; place-items: center; width: 26px; height: 26px; border-radius: 50%; font-size: 10px; font-weight: 700;
  background: var(--nav); color: var(--nav-text);
}
.accounts__mail { display: block; font-size: 12px; color: var(--muted); }
@media (max-width: 1100px) { .accounts__body { grid-template-columns: 1fr; } }
</style>
