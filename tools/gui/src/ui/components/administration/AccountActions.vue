<script setup lang="ts">
/**
 * What an administrator does to an account as a whole. A local account gets *Send password link* and
 * *Reset and sign out…*; an account from the identity provider has no password action at all. No
 * administrator ever sets a password: without mail the link is shown once, to be passed on; with mail it
 * is sent. *Disable…* previews what ends and is refused for the last active system administrator.
 */
import { inject, ref } from 'vue'
import { AccessRefused } from '../../../adapters/http/accessClient'
import { issuePasswordLink, updateAccount } from '../../../adapters/http/adminAccessClient'
import type { Account, PasswordLinkIssued } from '../../../domain/schemas/accessAdministration'
import type { NameOf } from '../../../domain/identityChangeRecords'
import { copyText } from '../../lib/clipboard'
import { toastKey } from '../../keys'
import ConfirmDialog from '../ConfirmDialog.vue'
import PreviewedChangeDialog from './PreviewedChangeDialog.vue'

const props = defineProps<{ account: Account, nameOf: NameOf }>()
const emit = defineEmits<{ changed: [] }>()
const toast = inject(toastKey, () => undefined)

type Asking = 'reset' | 'state' | 'sessions' | null
const asking = ref<Asking>(null)
const issued = ref<PasswordLinkIssued | null>(null)
const failure = ref<string | null>(null)

const said = (error: unknown): string => (error instanceof AccessRefused ? error.message : 'The server could not be reached.')

const sendLink = async (signOut: boolean): Promise<void> => {
  asking.value = null
  failure.value = null
  try {
    const link = await issuePasswordLink(props.account.id, signOut)
    if (link.delivery === 'sent') toast(`Password link sent to ${props.account.email ?? 'their address'}.`)
    else issued.value = link
    emit('changed')
  } catch (error) {
    failure.value = said(error)
  }
}

const endSessions = async (): Promise<void> => {
  asking.value = null
  try {
    await updateAccount(props.account.id, { end_sessions: true })
    toast(`${props.nameOf(props.account.id)} is signed out everywhere.`)
  } catch (error) {
    failure.value = said(error)
  }
}

const stateChanged = (): void => {
  asking.value = null
  toast(props.account.state === 'active' ? 'Account disabled.' : 'Account enabled.')
  emit('changed')
}
</script>

<template>
  <div class="account-actions">
    <div class="actions">
      <template v-if="account.origin === 'local'">
        <button
          type="button"
          class="btn btn--small"
          @click="sendLink(false)"
        >
          Send password link
        </button>
        <button
          type="button"
          class="btn btn--small"
          @click="asking = 'reset'"
        >
          Reset and sign out…
        </button>
      </template>
      <button
        type="button"
        class="btn btn--small"
        @click="asking = 'sessions'"
      >
        End sessions…
      </button>
      <button
        type="button"
        class="btn btn--small"
        :class="{ 'btn--danger': account.state === 'active' }"
        @click="asking = 'state'"
      >
        {{ account.state === 'active' ? 'Disable…' : 'Enable…' }}
      </button>
    </div>
    <p
      v-if="failure"
      class="field-error"
      role="alert"
    >
      {{ failure }}
    </p>
    <div
      v-if="issued"
      class="notice"
      data-testid="password-link"
    >
      <template v-if="issued.link">
        Pass this link on; it is shown once and works once.
        <code class="account-actions__link">{{ issued.link }}</code>
        <button
          type="button"
          class="btn btn--small"
          @click="copyText(issued.link ?? '')"
        >
          Copy
        </button>
      </template>
      <template v-else>
        {{ issued.reason ?? 'The link could not be sent.' }}
      </template>
    </div>
    <ConfirmDialog
      v-if="asking === 'reset'"
      :title="`Reset ${nameOf(account.id)}'s password?`"
      confirm-label="Reset and sign out"
      destructive
      @cancel="asking = null"
      @confirm="sendLink(true)"
    >
      <p>Their password stops working, their sessions and tokens end, and they get a link to set a new one.</p>
    </ConfirmDialog>
    <ConfirmDialog
      v-if="asking === 'sessions'"
      :title="`Sign ${nameOf(account.id)} out everywhere?`"
      confirm-label="End sessions"
      destructive
      @cancel="asking = null"
      @confirm="endSessions"
    >
      <p>Every browser signed in as them is signed out. Their tokens keep working.</p>
    </ConfirmDialog>
    <PreviewedChangeDialog
      v-if="asking === 'state'"
      :title="`${account.state === 'active' ? 'Disable' : 'Enable'} ${nameOf(account.id)}?`"
      :confirm-label="account.state === 'active' ? 'Disable' : 'Enable'"
      :destructive="account.state === 'active'"
      :changes="[{ kind: account.state === 'active' ? 'disable_account' : 'enable_account', account_id: account.id }]"
      :name-of="nameOf"
      @cancel="asking = null"
      @done="stateChanged"
    >
      <p v-if="account.state === 'active'">
        They cannot sign in, and their sessions and tokens end.
      </p>
    </PreviewedChangeDialog>
  </div>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.account-actions { display: flex; flex-direction: column; gap: 8px; }
.account-actions__link { display: block; word-break: break-all; margin: 6px 0; }
</style>
