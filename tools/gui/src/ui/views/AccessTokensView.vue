<script setup lang="ts">
/**
 * A user's own personal access tokens: make one, see where each was used, revoke one.
 *
 * A new token is shown once, here, with ready-made client configuration that reads it from an
 * environment variable or a file — the configuration itself never contains it. Everything beyond
 * reading is a choice the user makes for that token.
 */
import { onMounted, ref } from 'vue'
import {
  AccessRefused, createToken, listTokens, markTokenAddressesSeen, readClientConfiguration, revokeToken,
} from '../../adapters/http/accessClient'
import type { ClientSnippet, MintedToken, Token } from '../../domain/schemas/access'
import { copyText } from '../lib/clipboard'

const tokens = ref<readonly Token[]>([])
const failure = ref<string | null>(null)
const minted = ref<MintedToken | null>(null)
const snippets = ref<readonly ClientSnippet[]>([])

const name = ref('')
const write = ref(false)
const assurance = ref(false)
const destructive = ref(false)
const lifetimeDays = ref(30)

const when = (seconds: number | null): string =>
  seconds === null ? 'never' : new Date(seconds * 1000).toISOString().slice(0, 16).replace('T', ' ')

const reach = (token: Token): string =>
  [
    token.scope.write ? 'read and write' : 'read',
    token.scope.assurance ? 'assurance' : null,
    token.scope.destructive ? 'irreversible deletes' : null,
  ].filter(Boolean).join(', ')

const attempt = async (action: () => Promise<void>) => {
  failure.value = null
  try {
    await action()
  } catch (error) {
    failure.value = error instanceof AccessRefused ? error.message : 'The server could not be reached.'
  }
}

const load = () => attempt(async () => { tokens.value = await listTokens() })

const make = () => attempt(async () => {
  const made = await createToken({
    name: name.value, write: write.value, assurance: assurance.value,
    destructive: assurance.value && destructive.value, lifetime_days: lifetimeDays.value,
  })
  minted.value = made
  snippets.value = await readClientConfiguration(made.record.id)
  name.value = ''
  await load()
})

const revoke = (token: Token) => attempt(async () => {
  await revokeToken(token.id)
  if (minted.value?.record.id === token.id) minted.value = null
  await load()
})

const seen = (token: Token) => attempt(async () => {
  await markTokenAddressesSeen(token.id)
  await load()
})

onMounted(load)
</script>

<template>
  <div class="tokens">
    <h1 class="tokens-title">
      Access tokens
    </h1>
    <p class="tokens-lead">
      A token lets an MCP client, an agent or a script act as you, within what you choose here and never
      beyond what you may do yourself. It cannot administer.
    </p>

    <p
      v-if="failure"
      class="tokens-failure"
      role="alert"
    >
      {{ failure }}
    </p>

    <section
      v-if="minted"
      class="tokens-new"
      data-testid="new-token"
    >
      <h2>Your new token</h2>
      <p>
        Copy it now. It is not shown again. Keep it in an environment variable or a file only you can
        read, never in a project file.
      </p>
      <div class="tokens-secret">
        <code data-testid="token-text">{{ minted.token }}</code>
        <button
          type="button"
          @click="copyText(minted.token)"
        >
          Copy
        </button>
      </div>
      <div
        v-for="snippet in snippets"
        :key="snippet.id"
        class="tokens-snippet"
      >
        <h3>{{ snippet.title }}</h3>
        <pre :data-snippet="snippet.id">{{ snippet.text }}</pre>
        <button
          type="button"
          @click="copyText(snippet.text)"
        >
          Copy
        </button>
      </div>
      <button
        type="button"
        @click="minted = null"
      >
        I have stored it
      </button>
    </section>

    <form
      class="tokens-form"
      @submit.prevent="make"
    >
      <h2>Make a token</h2>
      <label class="tokens-field">
        <span>Name</span>
        <input
          v-model="name"
          name="name"
          required
          maxlength="120"
          placeholder="what it is for, e.g. laptop agent"
        >
      </label>
      <label class="tokens-check">
        <input
          v-model="write"
          type="checkbox"
          name="write"
        >
        May write (without this it only reads)
      </label>
      <label class="tokens-check">
        <input
          v-model="assurance"
          type="checkbox"
          name="assurance"
        >
        Reaches the assurance store
      </label>
      <label
        v-if="assurance"
        class="tokens-check"
      >
        <input
          v-model="destructive"
          type="checkbox"
          name="destructive"
        >
        May delete assurance content, which cannot be restored
      </label>
      <label class="tokens-field">
        <span>Lives for (days, at most 90)</span>
        <input
          v-model.number="lifetimeDays"
          name="lifetime_days"
          type="number"
          min="1"
          max="90"
          required
        >
      </label>
      <button type="submit">
        Make token
      </button>
    </form>

    <h2>Your tokens</h2>
    <p v-if="tokens.length === 0">
      None yet.
    </p>
    <table
      v-else
      class="tokens-table"
    >
      <thead>
        <tr>
          <th>Name</th><th>May</th><th>Expires</th><th>Last used</th><th>From</th><th />
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="token in tokens"
          :key="token.id"
          :class="{ revoked: token.revoked_at !== null }"
        >
          <td>{{ token.name }}</td>
          <td>{{ reach(token) }}</td>
          <td>{{ token.revoked_at !== null ? 'revoked' : when(token.expires_at) }}</td>
          <td>{{ when(token.last_used_at) }}</td>
          <td>
            {{ token.last_address ?? '—' }}
            <span
              v-if="token.used_from_a_new_address"
              class="tokens-flag"
              data-testid="new-address-flag"
            >
              used from a new address
              <button
                type="button"
                @click="seen(token)"
              >
                That was me
              </button>
            </span>
          </td>
          <td>
            <button
              v-if="token.revoked_at === null"
              type="button"
              @click="revoke(token)"
            >
              Revoke
            </button>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.tokens { max-width: 880px; }
.tokens-title { font-size: 20px; font-weight: 700; margin: 0 0 8px; }
.tokens h2 { font-size: 15px; font-weight: 700; margin: 24px 0 8px; }
.tokens h3 { font-size: 13px; font-weight: 600; margin: 12px 0 4px; }
.tokens-lead { font-size: 13px; color: var(--text-2); margin: 0 0 12px; }
.tokens-failure { font-size: 13px; color: #dc2626; }
.tokens-new { border: 1px solid var(--accent); border-radius: 6px; padding: 12px 16px; margin: 16px 0; }
.tokens-secret { display: flex; gap: 8px; align-items: center; margin: 8px 0; }
.tokens-secret code { word-break: break-all; background: var(--soft); padding: 4px 6px; border-radius: 4px; }
.tokens-snippet pre {
  background: var(--soft); border: 1px solid var(--border); border-radius: 4px; padding: 8px;
  overflow-x: auto; white-space: pre-wrap; word-break: break-all; margin: 0 0 4px;
}
.tokens-form { display: flex; flex-direction: column; gap: 8px; max-width: 420px; }
.tokens-field { display: flex; flex-direction: column; gap: 4px; font-size: 13px; color: var(--text-2); }
.tokens-field input {
  padding: 6px 8px; border: 1px solid var(--border); border-radius: 4px; background: var(--bg); color: var(--text);
}
.tokens-check { display: flex; gap: 8px; align-items: center; font-size: 13px; }
.tokens-table { width: 100%; border-collapse: collapse; font-size: 13px; }
.tokens-table th, .tokens-table td { text-align: left; padding: 6px 8px; border-bottom: 1px solid var(--border); }
.tokens-table tr.revoked td { color: var(--text-2); text-decoration: line-through; }
.tokens-flag { color: #b45309; font-weight: 600; margin-left: 6px; text-decoration: none; }
.tokens button { padding: 4px 10px; font-size: 13px; cursor: pointer; }
</style>
