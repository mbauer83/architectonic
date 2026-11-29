<script setup lang="ts">
/**
 * A new account: its name and e-mail address — which it signs in with — its roles and groups, an end,
 * and an invitation link to set its own password. Without mail the invitation is shown once, to be passed
 * on; with mail it is sent. A refusal is shown on the field it is about.
 *
 * The account is made first and its roles and groups then, as one batch: the batch has no change that
 * makes an account (Q30), so the roles of an account not yet made cannot be previewed.
 */
import { computed, inject, ref } from 'vue'
import { AccessRefused } from '../../../adapters/http/accessClient'
import { createAccount, issuePasswordLink, makeChanges, type IdentityChange } from '../../../adapters/http/adminAccessClient'
import type { Group, PasswordLinkIssued, Role } from '../../../domain/schemas/accessAdministration'
import { assignmentOf, type RolePlace, type RoleRow } from '../../../domain/rolePlaces'
import { dayToSeconds } from '../../../domain/posixTime'
import { copyText } from '../../lib/clipboard'
import { toastKey } from '../../keys'
import ConfirmDialog from '../ConfirmDialog.vue'
import RoleRowsEditor from './RoleRowsEditor.vue'

const props = defineProps<{ roles: readonly Role[], places: readonly RolePlace[], groups: readonly Group[] }>()
const emit = defineEmits<{ made: [], close: [] }>()
const toast = inject(toastKey, () => undefined)

const name = ref('')
const email = ref('')
const rows = ref<RoleRow[]>([])
const groupIds = ref<string[]>([])
const ends = ref('')
const failure = ref<{ field: string | null, message: string } | null>(null)
const busy = ref(false)
const invitation = ref<PasswordLinkIssued | null>(null)

const errorOn = (fields: readonly string[]): string | null =>
  (failure.value !== null && fields.includes(failure.value.field ?? '') ? failure.value.message : null)
const elsewhere = computed(() => (failure.value !== null && errorOn(['login', 'email', 'display_name']) === null
  ? failure.value.message : null))

const make = async (): Promise<void> => {
  busy.value = true
  failure.value = null
  try {
    const account = await createAccount({
      login: email.value.trim(), email: email.value.trim(), display_name: name.value.trim() || null,
      expires_at: ends.value === '' ? null : dayToSeconds(ends.value), system_administrator: false,
    })
    const subject = { kind: 'account' as const, id: account.id }
    const changes: IdentityChange[] = [
      ...rows.value.map((row) => assignmentOf(subject, row, props.places))
        .filter((change): change is NonNullable<typeof change> => change !== null),
      ...groupIds.value.map((groupId) => ({ kind: 'add_member' as const, group_id: groupId, account_id: account.id })),
    ]
    if (changes.length > 0) await makeChanges(changes)
    const link = await issuePasswordLink(account.id, false)
    emit('made')
    if (link.delivery === 'sent') {
      toast(`Invitation sent to ${email.value.trim()}.`)
      emit('close')
    } else {
      invitation.value = link
    }
  } catch (error) {
    failure.value = error instanceof AccessRefused
      ? { field: error.field, message: error.message }
      : { field: null, message: 'The server could not be reached.' }
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <ConfirmDialog
    v-if="invitation === null"
    title="New account"
    confirm-label="Make account"
    :blocked="email.trim() === ''"
    :busy="busy"
    @cancel="emit('close')"
    @confirm="make"
  >
    <form
      class="form"
      data-testid="new-account"
      @submit.prevent="make"
    >
      <label class="field">
        <span>Name</span>
        <input
          v-model="name"
          maxlength="200"
        >
      </label>
      <label class="field">
        <span>E-mail</span>
        <input
          v-model="email"
          type="email"
          required
          :aria-invalid="errorOn(['login', 'email']) !== null"
        >
        <span class="field-hint">They sign in with it.</span>
        <span
          v-if="errorOn(['login', 'email'])"
          class="field-error"
          role="alert"
        >{{ errorOn(['login', 'email']) }}</span>
      </label>
      <div class="field">
        <span>Roles</span>
        <RoleRowsEditor
          v-model="rows"
          :roles="roles"
          :places="places"
        />
      </div>
      <fieldset
        v-if="groups.length > 0"
        class="field new-account__groups"
      >
        <legend>Groups</legend>
        <label
          v-for="group in groups"
          :key="group.id"
          class="check"
        >
          <input
            v-model="groupIds"
            type="checkbox"
            :value="group.id"
          >
          {{ group.name }}
        </label>
      </fieldset>
      <label class="field">
        <span>Ends (optional)</span>
        <input
          v-model="ends"
          type="date"
        >
      </label>
      <p class="field-hint">
        Signs in with a password they set through an invitation link.
      </p>
      <p
        v-if="elsewhere"
        class="field-error"
        role="alert"
      >
        {{ elsewhere }}
      </p>
    </form>
  </ConfirmDialog>
  <ConfirmDialog
    v-else
    title="Account made"
    confirm-label="Done"
    @cancel="emit('close')"
    @confirm="emit('close')"
  >
    <p>Pass this invitation on. It is shown once and works once.</p>
    <code
      class="new-account__link"
      data-testid="invitation-link"
    >{{ invitation.link }}</code>
    <button
      type="button"
      class="btn btn--small"
      @click="copyText(invitation.link ?? '')"
    >
      Copy
    </button>
  </ConfirmDialog>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.new-account__groups { border: 0; padding: 0; margin: 0; }
.new-account__link { word-break: break-all; font-size: 12px; }
</style>
