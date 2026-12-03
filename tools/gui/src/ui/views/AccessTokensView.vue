<script setup lang="ts">
/**
 * A user's own personal access tokens: the list first, and the form to make one when asked — or at once
 * when there is none yet, so the account menu reaches the form in two steps.
 *
 * A new token is shown once, with client configuration that reads it from a file or a variable; leaving
 * before saying it is stored asks first. Revoking asks first. A token that stopped working stays listed
 * for fourteen days with *Create a replacement*, which opens the form filled from it.
 */
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import {
  listTokens, markTokenAddressesSeen, readClientConfiguration, refusalMessage, revokeToken, type TokenRequest,
} from '../../adapters/http/accessClient'
import type { ClientSnippet, MintedToken, Token } from '../../domain/schemas/access'
import { readableSpaces, stillListed } from '../../domain/accessTokens'
import { nowInSeconds } from '../../domain/posixTime'
import { useAccess } from '../composables/useAccess'
import TokenTable from '../components/tokens/TokenTable.vue'
import TokenForm from '../components/tokens/TokenForm.vue'
import MintedTokenPanel from '../components/tokens/MintedTokenPanel.vue'
import ConfirmDialog from '../components/ConfirmDialog.vue'

const { state } = useAccess()
const tokens = ref<readonly Token[] | null>(null)
const failure = ref<string | null>(null)
const minted = ref<MintedToken | null>(null)
const snippets = ref<readonly ClientSnippet[]>([])
const formOpen = ref(false)
const startFrom = ref<TokenRequest | null>(null)
const revoking = ref<Token | null>(null)
const now = ref(nowInSeconds())

const engagements = computed(() => {
  const all = state.value?.engagements ?? []
  const here = state.value?.engagement
  return here ? [here, ...all.filter((name) => name !== here)] : all
})
const spaces = computed(() => readableSpaces(state.value?.mask?.cells ?? [], engagements.value))
const listed = computed(() => (tokens.value ?? []).filter((token) => stillListed(token, now.value)))

const attempt = async (act: () => Promise<void>): Promise<void> => {
  failure.value = null
  try {
    await act()
  } catch (error) {
    failure.value = refusalMessage(error)
  }
}

const load = () => attempt(async () => {
  tokens.value = await listTokens()
  now.value = nowInSeconds()
  if (listed.value.length === 0) formOpen.value = true
})

const made = (token: MintedToken) => attempt(async () => {
  minted.value = token
  formOpen.value = false
  startFrom.value = null
  snippets.value = await readClientConfiguration(token.record.id)
  await load()
})

const revoke = () => attempt(async () => {
  const token = revoking.value
  revoking.value = null
  if (token === null) return
  await revokeToken(token.id)
  if (minted.value?.record.id === token.id) minted.value = null
  await load()
})

const seen = (token: Token) => attempt(async () => {
  await markTokenAddressesSeen(token.id)
  await load()
})

const replace = (token: Token): void => {
  startFrom.value = {
    name: token.name, engagements: token.scope.engagements, spaces: token.scope.spaces, write: token.scope.write,
    assurance: token.scope.assurance, destructive: token.scope.destructive, lifetime_days: 30,
  }
  formOpen.value = true
}

const LEAVE_QUESTION = 'Leave without storing the token? It is not shown again.'
onBeforeRouteLeave(() => minted.value === null || window.confirm(LEAVE_QUESTION))
const onUnload = (event: BeforeUnloadEvent): void => {
  if (minted.value !== null) event.preventDefault()
}
onMounted(() => {
  window.addEventListener('beforeunload', onUnload)
  void load()
})
onBeforeUnmount(() => window.removeEventListener('beforeunload', onUnload))
</script>

<template>
  <div class="tokens">
    <div class="actions tokens__head">
      <p class="page-lead">
        A token lets an agent or a script act as you, within its scope and never beyond what you may do.
      </p>
      <button
        v-if="!formOpen && listed.length > 0"
        type="button"
        class="btn btn--primary"
        @click="startFrom = null; formOpen = true"
      >
        New token
      </button>
    </div>
    <p
      v-if="failure"
      class="notice notice--danger"
      role="alert"
    >
      {{ failure }}
    </p>
    <MintedTokenPanel
      v-if="minted"
      :minted="minted"
      :snippets="snippets"
      @stored="minted = null"
    />
    <TokenForm
      v-if="formOpen"
      :key="startFrom?.name ?? 'new'"
      :engagements="engagements"
      :spaces="spaces"
      :start-from="startFrom"
      @made="made"
      @cancel="formOpen = false"
    />
    <TokenTable
      v-if="listed.length > 0"
      :tokens="listed"
      :now="now"
      @revoke="revoking = $event"
      @seen="seen"
      @replace="replace"
    />
    <ConfirmDialog
      v-if="revoking"
      :title="`Revoke ${revoking.name}?`"
      confirm-label="Revoke"
      destructive
      @cancel="revoking = null"
      @confirm="revoke"
    >
      <p>Anything using it is refused from now on. This cannot be undone.</p>
    </ConfirmDialog>
  </div>
</template>

<style scoped src="../styles/accessPages.css"></style>
<style scoped>
.tokens { display: flex; flex-direction: column; gap: 16px; }
.tokens__head { justify-content: space-between; }
.tokens__head .page-lead { margin: 0; }
</style>
