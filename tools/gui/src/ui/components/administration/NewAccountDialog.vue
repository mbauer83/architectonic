<script setup lang="ts">
/**
 * A new account: its name and e-mail address — which it signs in with — its roles and groups, an end,
 * and how it gets its first password. All of it is one batch, previewed before it is made: the account is
 * made by `create_account`, and its roles and memberships name it as `new:<ref>` until it has an id.
 *
 * The first password comes by an invitation link — shown once without mail, sent with mail — or, where
 * the deployment allows it (`auth.initial_password`), is typed here by the administrator.
 */
import { computed, inject, ref } from 'vue'
import { AccessRefused } from '../../../adapters/http/accessClient'
import { issuePasswordLink, type IdentityChange } from '../../../adapters/http/adminAccessClient'
import type { ChangesMade, Group, PasswordLinkIssued, Role } from '../../../domain/schemas/accessAdministration'
import type { NameOf } from '../../../domain/identityChangeRecords'
import { assignmentOf, type RolePlace, type RoleRow } from '../../../domain/rolePlaces'
import { dayToSeconds } from '../../../domain/posixTime'
import { copyText } from '../../lib/clipboard'
import { toastKey } from '../../keys'
import ConfirmDialog from '../ConfirmDialog.vue'
import PreviewedChangeDialog from './PreviewedChangeDialog.vue'
import RoleRowsEditor from './RoleRowsEditor.vue'

const props = defineProps<{
  roles: readonly Role[]
  places: readonly RolePlace[]
  groups: readonly Group[]
  initialPasswordAllowed: boolean
  nameOf: NameOf
}>()
const emit = defineEmits<{ made: [], close: [] }>()
const toast = inject(toastKey, () => undefined)

/** How the batch names the account it makes, before it has an id. */
const REF = 'account'
const NEW_ACCOUNT = `new:${REF}`

const name = ref('')
const email = ref('')
const rows = ref<RoleRow[]>([])
const groupIds = ref<string[]>([])
const ends = ref('')
const signIn = ref<'invitation' | 'password'>('invitation')
const password = ref('')
const stage = ref<'form' | 'preview' | 'made'>('form')
const failure = ref<string | null>(null)
const invitation = ref<PasswordLinkIssued | null>(null)

const typedPassword = computed(() => (props.initialPasswordAllowed && signIn.value === 'password' ? password.value : null))
const changes = computed<IdentityChange[]>(() => {
  const subject = { kind: 'account' as const, id: NEW_ACCOUNT }
  return [
    {
      kind: 'create_account', ref: REF, login: email.value.trim(), email: email.value.trim(),
      display_name: name.value.trim() || null, expires_at: ends.value === '' ? null : dayToSeconds(ends.value),
      system_administrator: false, password: typedPassword.value,
    },
    ...rows.value.map((row) => assignmentOf(subject, row, props.places))
      .filter((change): change is NonNullable<typeof change> => change !== null),
    ...groupIds.value.map((groupId) => ({ kind: 'add_member' as const, group_id: groupId, account_id: NEW_ACCOUNT })),
  ]
})
/**
 * The account being made is named as it was typed: by its ref in the batch, and — in the preview, which
 * names it by the id it would get — as the one account nobody can name yet. This batch makes exactly one.
 */
const named: NameOf = (id) => {
  const known = id === NEW_ACCOUNT ? id : props.nameOf(id)
  return known === id ? (name.value.trim() || email.value.trim()) : known
}

const made = async (_count: number, answer: ChangesMade): Promise<void> => {
  emit('made')
  const id = answer.created[REF]
  if (typedPassword.value !== null || id === undefined) {
    toast(`${named(NEW_ACCOUNT)} can sign in with the password you gave.`)
    emit('close')
    return
  }
  try {
    const link = await issuePasswordLink(id, false)
    if (link.delivery === 'sent') {
      toast(`Invitation sent to ${email.value.trim()}.`)
      emit('close')
      return
    }
    invitation.value = link
    stage.value = 'made'
  } catch (error) {
    failure.value = error instanceof AccessRefused ? error.message : 'The server could not be reached.'
    stage.value = 'made'
  }
}
</script>

<template>
  <ConfirmDialog
    v-if="stage === 'form'"
    title="New account"
    confirm-label="Preview"
    :blocked="email.trim() === '' || (signIn === 'password' && password === '')"
    @cancel="emit('close')"
    @confirm="stage = 'preview'"
  >
    <form
      class="form"
      data-testid="new-account"
      @submit.prevent="stage = 'preview'"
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
        >
        <span class="field-hint">They sign in with it.</span>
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
        class="field new-account__set"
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
      <fieldset
        v-if="initialPasswordAllowed"
        class="field new-account__set"
        data-testid="first-password"
      >
        <legend>First password</legend>
        <label class="check"><input
          v-model="signIn"
          type="radio"
          value="invitation"
        > An invitation link; they choose it</label>
        <label class="check"><input
          v-model="signIn"
          type="radio"
          value="password"
        > I give it to them</label>
        <input
          v-if="signIn === 'password'"
          v-model="password"
          class="input"
          type="password"
          autocomplete="new-password"
          aria-label="First password"
        >
      </fieldset>
      <p
        v-else
        class="field-hint"
      >
        They choose their password through an invitation link.
      </p>
    </form>
  </ConfirmDialog>
  <PreviewedChangeDialog
    v-else-if="stage === 'preview'"
    :title="`Make ${named(NEW_ACCOUNT)}'s account`"
    confirm-label="Make account"
    :changes="changes"
    :name-of="named"
    @cancel="stage = 'form'"
    @done="made"
  >
    <p>
      One account{{ rows.length > 0 ? `, ${rows.length} ${rows.length === 1 ? 'role' : 'roles'}` : '' }}{{
        groupIds.length > 0 ? `, ${groupIds.length} ${groupIds.length === 1 ? 'group' : 'groups'}` : '' }}, made together.
    </p>
  </PreviewedChangeDialog>
  <ConfirmDialog
    v-else
    title="Account made"
    confirm-label="Done"
    @cancel="emit('close')"
    @confirm="emit('close')"
  >
    <template v-if="invitation?.link">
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
    </template>
    <p
      v-else
      role="alert"
    >
      {{ failure ?? invitation?.reason ?? 'The invitation could not be issued; send a password link from the account.' }}
    </p>
  </ConfirmDialog>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.new-account__set { border: 0; padding: 0; margin: 0; }
.new-account__link { word-break: break-all; font-size: 12px; }
</style>
