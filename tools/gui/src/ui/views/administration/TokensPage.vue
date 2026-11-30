<script setup lang="ts">
/**
 * Every personal access token of the deployment, in the same table as one's own, with its owner. Narrowed
 * by owner, by whether it works, and to those used from a new address; revoked one by one or several at
 * once. Nobody makes a token for someone else: a token is made by its owner, in their own session.
 */
import { computed, inject, onMounted, ref } from 'vue'
import { AccessRefused } from '../../../adapters/http/accessClient'
import { listAllTokens, revokeAnyToken } from '../../../adapters/http/adminAccessClient'
import type { OwnedToken } from '../../../domain/schemas/accessAdministration'
import { stillListed, tokenState } from '../../../domain/accessTokens'
import { nowInSeconds } from '../../../domain/posixTime'
import { toastKey } from '../../keys'
import TokenTable from '../../components/tokens/TokenTable.vue'
import ConfirmDialog from '../../components/ConfirmDialog.vue'

const toast = inject(toastKey, () => undefined)
const tokens = ref<readonly OwnedToken[]>([])
const failure = ref<string | null>(null)
const owner = ref('')
const which = ref<'' | 'active' | 'flagged'>('active')
const chosen = ref<ReadonlySet<string>>(new Set())
const revoking = ref<readonly OwnedToken[] | null>(null)
const now = ref(nowInSeconds())

const shown = computed(() => tokens.value
  .filter((token) => stillListed(token, now.value))
  .filter((token) => owner.value === '' || (token.owner_login ?? '').toLowerCase().includes(owner.value.toLowerCase()))
  .filter((token) => which.value === '' || tokenState(token, now.value) === 'active')
  .filter((token) => which.value !== 'flagged' || token.used_from_a_new_address))

const load = async (): Promise<void> => {
  try {
    tokens.value = await listAllTokens()
    now.value = nowInSeconds()
  } catch (error) {
    failure.value = error instanceof AccessRefused ? error.message : 'The server could not be reached.'
  }
}
const choose = (id: string, on: boolean): void => {
  const next = new Set(chosen.value)
  if (on) next.add(id)
  else next.delete(id)
  chosen.value = next
}
const revoke = async (): Promise<void> => {
  const these = revoking.value ?? []
  revoking.value = null
  const results = await Promise.allSettled(these.map((token) => revokeAnyToken(token.id)))
  const done = results.filter((result) => result.status === 'fulfilled').length
  toast(`${done} ${done === 1 ? 'token' : 'tokens'} revoked.`, done === these.length ? 'info' : 'warn')
  chosen.value = new Set()
  await load()
}

onMounted(load)
</script>

<template>
  <div class="tokens-admin">
    <h1 class="page-title">
      Tokens
    </h1>
    <p class="page-lead">
      Every personal access token. Each is made by its owner; here they can only be revoked.
    </p>
    <div class="actions tokens-admin__filters">
      <input
        v-model="owner"
        class="input"
        type="search"
        placeholder="Owner"
        aria-label="Owner"
      >
      <select
        v-model="which"
        class="input"
        aria-label="Which tokens"
      >
        <option value="active">
          Working
        </option>
        <option value="flagged">
          Used from a new address
        </option>
        <option value="">
          Also ended in the last 14 days
        </option>
      </select>
      <button
        v-if="chosen.size > 0"
        type="button"
        class="btn btn--danger"
        @click="revoking = tokens.filter((token) => chosen.has(token.id))"
      >
        Revoke {{ chosen.size }}…
      </button>
    </div>
    <p
      v-if="failure"
      class="notice notice--danger"
      role="alert"
    >
      {{ failure }}
    </p>
    <TokenTable
      :tokens="shown"
      :now="now"
      show-owner
      :chosen="chosen"
      @choose="choose"
      @revoke="(token) => { revoking = [token] }"
    />
    <ConfirmDialog
      v-if="revoking"
      :title="revoking.length === 1 ? `Revoke ${revoking[0]?.name}?` : `Revoke ${revoking.length} tokens?`"
      confirm-label="Revoke"
      destructive
      @cancel="revoking = null"
      @confirm="revoke"
    >
      <p>Anything using {{ revoking.length === 1 ? 'it' : 'them' }} is refused from now on. Their owners can make new ones.</p>
    </ConfirmDialog>
  </div>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.tokens-admin { display: flex; flex-direction: column; gap: 10px; }
.tokens-admin__filters .input[type="search"] { min-width: 220px; }
</style>
