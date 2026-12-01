<script setup lang="ts">
/**
 * One group: the place it belongs to, its members with their ends, and — for an administrator of that
 * place — renaming, adding and removing members, and deleting it after a preview. A group of a place the
 * caller does not administer is read only, and says who chooses its members.
 */
import { inject, ref } from 'vue'
import { refusalMessage } from '../../../adapters/http/accessClient'
import { deleteGroup, makeChanges, renameGroup } from '../../../adapters/http/adminAccessClient'
import type { AccountName } from '../../../domain/schemas/access'
import type { Group, IdentityChangePreview } from '../../../domain/schemas/accessAdministration'
import type { NameOf } from '../../../domain/identityChangeRecords'
import { shownDay } from '../../../domain/posixTime'
import { toastKey } from '../../keys'
import ConfirmDialog from '../ConfirmDialog.vue'
import ChangePreview from './ChangePreview.vue'
import AddMembersDialog from './AddMembersDialog.vue'
import DeactivatedMarker from './DeactivatedMarker.vue'

const props = defineProps<{ group: Group, mayChange: boolean, accounts: readonly AccountName[], nameOf: NameOf }>()
const emit = defineEmits<{ changed: [], deleted: [] }>()
const toast = inject(toastKey, () => undefined)

const failure = ref<string | null>(null)
const adding = ref(false)
const deleting = ref<IdentityChangePreview | null>(null)
const place = (group: Group): string => (group.scope === 'deployment' ? 'the deployment' : group.engagement ?? '')

const attempt = async (act: () => Promise<void>): Promise<void> => {
  failure.value = null
  try {
    await act()
  } catch (error) {
    failure.value = refusalMessage(error)
  }
}

const rename = (event: Event) => attempt(async () => {
  const name = (event.target as HTMLInputElement).value.trim()
  if (name === '' || name === props.group.name) return
  await renameGroup(props.group.id, name)
  emit('changed')
})

const remove = (accountId: string, expiresAt: number | null) => attempt(async () => {
  await makeChanges([{ kind: 'remove_member', group_id: props.group.id, account_id: accountId }])
  toast(`Removed ${props.nameOf(accountId)} from ${props.group.name}.`, 'info', 8000, {
    label: 'Undo',
    run: () => {
      void makeChanges([{ kind: 'add_member', group_id: props.group.id, account_id: accountId, expires_at: expiresAt }])
        .then(() => emit('changed'))
    },
  })
  emit('changed')
})

const askDelete = () => attempt(async () => {
  deleting.value = (await deleteGroup(props.group.id, true))
    ?? { digest: '', gained: [], gained_total: 0, lost: [], lost_total: 0 }
})
const confirmDelete = () => attempt(async () => {
  deleting.value = null
  await deleteGroup(props.group.id)
  toast(`Deleted ${props.group.name}.`)
  emit('deleted')
})

const added = (): void => {
  adding.value = false
  emit('changed')
}
</script>

<template>
  <aside
    class="card group"
    data-testid="group-detail"
  >
    <input
      v-if="mayChange"
      class="input group__name"
      aria-label="Group name"
      :value="group.name"
      @change="rename"
    >
    <h2
      v-else
      class="group__title"
    >
      {{ group.name }}
    </h2>
    <p class="muted">
      Belongs to {{ place(group) }}.
      <DeactivatedMarker
        v-if="group.deactivated"
        :deactivated="group.deactivated"
      />
      <template v-if="group.holds_roles_on.length > 0">
        Holds roles on {{ group.holds_roles_on.map((place) => place.replace(':', ' ')).join(', ') }}.
      </template>
    </p>
    <p
      v-if="!mayChange"
      class="notice"
      data-testid="group-read-only"
    >
      Only administrators of {{ place(group) }} choose its members.
    </p>
    <p
      v-if="failure"
      class="field-error"
      role="alert"
    >
      {{ failure }}
    </p>
    <div class="group__head">
      <h3>Members · {{ group.members.length }}</h3>
      <button
        v-if="mayChange"
        type="button"
        class="btn btn--small"
        @click="adding = true"
      >
        + Add members
      </button>
    </div>
    <p
      v-for="member in group.members"
      :key="member.account_id"
      class="group__member"
    >
      <span>{{ nameOf(member.account_id) }}
        <span class="muted">{{ member.expires_at === null ? '' : `until ${shownDay(member.expires_at)}` }}</span></span>
      <button
        v-if="mayChange"
        type="button"
        class="btn btn--small"
        @click="remove(member.account_id, member.expires_at)"
      >
        Remove
      </button>
    </p>
    <div
      v-if="mayChange"
      class="actions group__foot"
    >
      <button
        type="button"
        class="btn btn--small btn--danger"
        @click="askDelete"
      >
        Delete group…
      </button>
    </div>
    <AddMembersDialog
      v-if="adding"
      :group="group"
      :accounts="accounts"
      :name-of="nameOf"
      @cancel="adding = false"
      @done="added"
    />
    <ConfirmDialog
      v-if="deleting"
      :title="`Delete ${group.name}?`"
      confirm-label="Delete group"
      destructive
      @cancel="deleting = null"
      @confirm="confirmDelete"
    >
      <p>Its members leave it and the roles it holds end.</p>
      <ChangePreview
        :preview="deleting"
        :name-of="nameOf"
      />
    </ConfirmDialog>
  </aside>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.group { display: flex; flex-direction: column; gap: 8px; font-size: 13px; }
.group__title { font-size: 16px; margin: 0; }
.group__name { font-size: 15px; font-weight: 600; }
.group p { margin: 0; }
.group__head { display: flex; justify-content: space-between; align-items: center; margin-top: 8px; }
.group__head h3 {
  font-size: 11px; font-weight: 600; letter-spacing: .05em; text-transform: uppercase; color: var(--muted); margin: 0;
}
.group__member { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
.group__foot { margin-top: 8px; }
</style>
