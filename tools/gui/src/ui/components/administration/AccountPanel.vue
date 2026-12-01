<script setup lang="ts">
/**
 * One account: what it reaches and through what — its roles with *+ Add role* at the head and *Remove*
 * on each, its groups with *+ Add to group*, its tokens — and the account itself, with its name (a local
 * account's) and its end date edited in place. A removal applies at once and offers *Undo*.
 */
import { computed, inject, ref, watch } from 'vue'
import { refusalMessage } from '../../../adapters/http/accessClient'
import {
  listAssignments, makeChanges, readAccountGrants, updateAccount,
} from '../../../adapters/http/adminAccessClient'
import type { Account, AccountGrants, Assignment, Group, Role } from '../../../domain/schemas/accessAdministration'
import type { Grant } from '../../../domain/schemas/access'
import type { NameOf } from '../../../domain/identityChangeRecords'
import { removalOf, restorationOf, type RolePlace } from '../../../domain/rolePlaces'
import { initialsOf } from '../../../domain/accessRoles'
import { tokenReach, tokenPlaces } from '../../../domain/accessTokens'
import { dayToSeconds, secondsToDay, shownDay } from '../../../domain/posixTime'
import { toastKey } from '../../keys'
import GrantLine from '../GrantLine.vue'
import AccountActions from './AccountActions.vue'
import AddressConflictMarker from './AddressConflictMarker.vue'
import GiveRolesDialog from './GiveRolesDialog.vue'
import AddToGroupDialog from './AddToGroupDialog.vue'
import DeactivatedMarker from './DeactivatedMarker.vue'

const props = defineProps<{
  account: Account
  here: string | null
  roles: readonly Role[]
  places: readonly RolePlace[]
  groups: readonly Group[]
  nameOf: NameOf
}>()
const emit = defineEmits<{ changed: [], close: [] }>()
const toast = inject(toastKey, () => undefined)

const grants = ref<AccountGrants | null>(null)
const deactivated = ref<readonly Assignment[]>([])
const failure = ref<string | null>(null)
const adding = ref<'role' | 'group' | null>(null)
const name = computed(() => props.account.display_name ?? props.account.login ?? props.account.id)
const memberships = computed(() => (grants.value?.groups ?? []).map((id) => ({
  id, deactivated: props.groups.find((group) => group.id === id)?.deactivated,
})))

let loadVersion = 0
const load = async (): Promise<void> => {
  const accountId = props.account.id
  const version = ++loadVersion
  const [held, assignments] = await Promise.allSettled([readAccountGrants(accountId), listAssignments()])
  if (version !== loadVersion) return
  grants.value = held.status === 'fulfilled' ? held.value : null
  deactivated.value = assignments.status === 'fulfilled' ? assignments.value.filter((assignment) =>
    assignment.deactivated !== null && (assignment.subject_kind === 'account'
      ? assignment.subject_id === accountId
      : grants.value?.groups.includes(assignment.subject_id) === true)) : []
  if (held.status === 'rejected') failure.value = refusalMessage(held.reason)
  else if (assignments.status === 'rejected') failure.value = refusalMessage(assignments.reason)
}
watch(() => props.account.id, async () => {
  grants.value = null
  deactivated.value = []
  failure.value = null
  await load()
}, { immediate: true })

const changed = async (): Promise<void> => {
  adding.value = null
  emit('changed')
  await load()
}

const removeRole = async (grant: Grant): Promise<void> => {
  const removal = removalOf(grant, props.here)
  if (removal === null) return
  try {
    await makeChanges([removal])
    toast(`Removed ${grant.role} from ${name.value}.`, 'info', 8000, {
      label: 'Undo', run: () => { void makeChanges([restorationOf(removal, grant.expires_at)]).then(changed) },
    })
    await changed()
  } catch (error) {
    failure.value = refusalMessage(error)
  }
}

const removeFromGroup = async (groupId: string): Promise<void> => {
  try {
    await makeChanges([{ kind: 'remove_member', group_id: groupId, account_id: props.account.id }])
    toast(`Removed ${name.value} from ${props.nameOf(groupId)}.`, 'info', 8000, {
      label: 'Undo',
      run: () => {
        void makeChanges([{ kind: 'add_member', group_id: groupId, account_id: props.account.id }]).then(changed)
      },
    })
    await changed()
  } catch (error) {
    failure.value = refusalMessage(error)
  }
}

/** Change one field of the account in place; a save offers *Undo*, which puts the old value back. */
const edit = async (change: { display_name?: string | null, expires_at?: number | null }, undo: typeof change) => {
  try {
    await updateAccount(props.account.id, change)
    toast('Saved.', 'info', 8000, {
      label: 'Undo', run: () => { void updateAccount(props.account.id, undo).then(changed) },
    })
    emit('changed')
  } catch (error) {
    failure.value = refusalMessage(error)
  }
}
const onEndDate = (event: Event): void => {
  const day = (event.target as HTMLInputElement).value
  void edit({ expires_at: day === '' ? null : dayToSeconds(day) }, { expires_at: props.account.expires_at })
}
const onName = (event: Event): void => {
  const typed = (event.target as HTMLInputElement).value.trim()
  if (typed !== (props.account.display_name ?? '')) {
    void edit({ display_name: typed === '' ? null : typed }, { display_name: props.account.display_name })
  }
}
</script>

<template>
  <aside
    class="card panel"
    data-testid="account-panel"
  >
    <header class="panel__head">
      <span class="panel__avatar">{{ initialsOf(name) }}</span>
      <span class="panel__who">
        <strong>{{ name }}</strong>
        <span class="muted">{{ account.email ?? account.login }} ·
          {{ account.origin === 'local'
            ? 'local account' : `from ${account.provider ?? 'the identity provider'}` }}</span>
      </span>
      <button
        type="button"
        class="btn btn--small"
        aria-label="Close"
        @click="emit('close')"
      >
        ×
      </button>
    </header>
    <AddressConflictMarker
      v-if="account.address_conflict"
      :conflict="account.address_conflict"
    />
    <AccountActions
      :account="account"
      :name-of="nameOf"
      @changed="changed"
    />
    <p
      v-if="failure"
      class="field-error"
      role="alert"
    >
      {{ failure }}
    </p>
    <div class="panel__section">
      <h3>Roles</h3>
      <button
        type="button"
        class="btn btn--small"
        @click="adding = 'role'"
      >
        + Add role
      </button>
    </div>
    <p
      v-if="grants?.system_administrator"
      class="panel__line"
    >
      <strong>System administrator</strong> — managed under Deployment.
    </p>
    <p
      v-for="grant in grants?.direct ?? []"
      :key="`${grant.role}|${grant.engagement}|${grant.space}`"
      class="panel__line"
    >
      <GrantLine :grant="grant" />
      <button
        v-if="removalOf(grant, here)"
        type="button"
        class="btn btn--small"
        @click="removeRole(grant)"
      >
        Remove
      </button>
    </p>
    <p
      v-for="grant in grants?.through_groups ?? []"
      :key="`g|${grant.subject_id}|${grant.role}|${grant.engagement}|${grant.space}`"
      class="panel__line muted"
    >
      <GrantLine
        :grant="grant"
        through-group
      />
    </p>
    <p
      v-for="assignment in deactivated"
      :key="assignment.id"
      class="panel__line muted"
    >
      <GrantLine
        :grant="assignment"
        :through-group="assignment.subject_kind === 'group'"
      />
      <DeactivatedMarker
        v-if="assignment.deactivated"
        :deactivated="assignment.deactivated"
      />
    </p>
    <div class="panel__section">
      <h3>Groups</h3>
      <button
        type="button"
        class="btn btn--small"
        @click="adding = 'group'"
      >
        + Add to group
      </button>
    </div>
    <p
      v-if="grants?.groups.length === 0"
      class="panel__line muted"
    >
      none
    </p>
    <p
      v-for="group in memberships"
      :key="group.id"
      class="panel__line"
    >
      <span>{{ nameOf(group.id) }}
        <DeactivatedMarker
          v-if="group.deactivated"
          :deactivated="group.deactivated"
        />
      </span>
      <button
        type="button"
        class="btn btn--small"
        @click="removeFromGroup(group.id)"
      >
        Remove
      </button>
    </p>
    <h3 class="panel__title">
      Tokens
    </h3>
    <p
      v-if="grants?.tokens.length === 0"
      class="panel__line muted"
    >
      none
    </p>
    <p
      v-for="token in grants?.tokens ?? []"
      :key="token.id"
      class="panel__line"
    >
      <span>{{ token.name }} <span class="muted">· {{ tokenPlaces(token) }} · {{ tokenReach(token) }}</span></span>
      <span class="muted">until {{ shownDay(token.expires_at) }}</span>
    </p>
    <h3 class="panel__title">
      Account
    </h3>
    <dl class="facts">
      <dt>Name</dt>
      <dd>
        <input
          v-if="account.origin === 'local'"
          class="input"
          aria-label="Name"
          :value="account.display_name ?? ''"
          @change="onName"
        >
        <span v-else>{{ account.display_name ?? '—' }}</span>
      </dd>
      <dt>Ends</dt>
      <dd>
        <input
          class="input"
          type="date"
          aria-label="Ends"
          :value="secondsToDay(account.expires_at)"
          @change="onEndDate"
        >
      </dd>
      <dt>State</dt>
      <dd>{{ account.state }}</dd>
      <dt>Made</dt>
      <dd>{{ shownDay(account.created_at) }}</dd>
    </dl>
    <GiveRolesDialog
      v-if="adding === 'role'"
      :subjects="[{ kind: 'account', id: account.id }]"
      :roles="roles"
      :places="places"
      :name-of="nameOf"
      @cancel="adding = null"
      @done="changed"
    />
    <AddToGroupDialog
      v-if="adding === 'group'"
      :account-ids="[account.id]"
      :groups="groups"
      :name-of="nameOf"
      @cancel="adding = null"
      @done="changed"
    />
  </aside>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.panel { display: flex; flex-direction: column; gap: 8px; font-size: 13px; }
.panel__head { display: flex; gap: 10px; align-items: center; }
.panel__who { flex: 1; display: flex; flex-direction: column; }
.panel__who strong { font-size: 16px; color: var(--accent); }
.panel__avatar {
  display: grid; place-items: center; width: 36px; height: 36px; border-radius: 50%; background: var(--nav);
  color: var(--nav-text); font-weight: 700;
}
.panel__section { display: flex; justify-content: space-between; align-items: center; margin-top: 8px; }
.panel h3 {
  font-size: 11px; font-weight: 600; letter-spacing: .05em; text-transform: uppercase; color: var(--muted); margin: 0;
}
.panel h3.panel__title { margin-top: 8px; }
.panel__line { display: flex; justify-content: space-between; gap: 8px; align-items: center; margin: 0; }
.panel__line :deep(.grant-line) { flex: 1; }
</style>
