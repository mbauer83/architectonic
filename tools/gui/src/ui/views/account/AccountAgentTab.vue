<script setup lang="ts">
/**
 * Connecting an MCP client to this engagement, in three steps: the address to give it, a token (or, over
 * HTTPS, the client's own sign-in through the consent page), and the configuration for the client.
 * The configuration reads the token from a file or a variable; the token itself was shown once.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { apiUrl } from '../../../adapters/http/apiAddress'
import { listTokens, readClientConfiguration, refusalMessage } from '../../../adapters/http/accessClient'
import type { ClientSnippet, Token } from '../../../domain/schemas/access'
import { tokenReach, tokenState } from '../../../domain/accessTokens'
import { nowInSeconds, shownDay } from '../../../domain/posixTime'
import { useAccess } from '../../composables/useAccess'
import { copyText } from '../../lib/clipboard'
import { ACCOUNT_ADDRESSES } from '../../router/accountAddresses'

const { state } = useAccess()
const engagement = computed(() => state.value?.engagement ?? state.value?.engagements[0] ?? 'this deployment')
const overHttps = computed(() => state.value?.transport === 'https')
const addresses = computed(() => [
  { url: new URL(apiUrl('/mcp/read'), window.location.origin).toString(), does: 'reads' },
  { url: new URL(apiUrl('/mcp/write'), window.location.origin).toString(), does: 'reads and writes' },
])

/** The active tokens; null until they are read, so the step offers neither a token nor a new one before then. */
const tokens = ref<readonly Token[] | null>(null)
const chosen = ref<string>('')
const snippets = ref<readonly ClientSnippet[]>([])
const shownSnippet = ref<string>('')
const failure = ref<string | null>(null)

const shown = computed(() => snippets.value.find((snippet) => snippet.id === shownSnippet.value) ?? snippets.value[0])

onMounted(async () => {
  try {
    const now = nowInSeconds()
    const active = (await listTokens()).filter((token) => tokenState(token, now) === 'active')
    tokens.value = active
    chosen.value = active[0]?.id ?? ''
  } catch (error) {
    failure.value = refusalMessage(error)
  }
})
watch(chosen, async (id) => {
  snippets.value = id === '' ? [] : await readClientConfiguration(id).catch(() => [])
})
</script>

<template>
  <section
    class="agent"
    data-testid="connect-agent"
  >
    <p class="page-lead">
      Connect an MCP client, such as Claude Desktop or an IDE agent, to <strong>{{ engagement }}</strong>.
    </p>
    <p
      v-if="failure"
      class="notice notice--danger"
      role="alert"
    >
      {{ failure }}
    </p>
    <ol class="steps">
      <li class="step">
        <h2>The address</h2>
        <div
          v-for="address in addresses"
          :key="address.url"
          class="actions step__line"
        >
          <code>{{ address.url }}</code>
          <button
            type="button"
            class="btn btn--small"
            @click="copyText(address.url)"
          >
            Copy
          </button>
          <span class="muted">{{ address.does }}</span>
        </div>
      </li>
      <li class="step">
        <h2>{{ overHttps ? 'Sign in from the client' : 'A token' }}</h2>
        <p
          v-if="overHttps"
          class="step__text"
        >
          The client opens a page here where you allow it; it is then listed under Connected apps.
          A token still works for scripts.
        </p>
        <div
          v-if="tokens !== null && tokens.length > 0"
          class="actions step__line"
        >
          <select
            v-model="chosen"
            class="input"
            aria-label="Token"
          >
            <option
              v-for="token in tokens"
              :key="token.id"
              :value="token.id"
            >
              {{ token.name }} · {{ tokenReach(token) }} · until {{ shownDay(token.expires_at) }}
            </option>
          </select>
          <span class="muted">the token itself was shown once; use the file you stored it in</span>
        </div>
        <RouterLink
          v-else-if="tokens !== null"
          class="btn btn--primary step__make"
          :to="ACCOUNT_ADDRESSES.tokens"
        >
          Make a token
        </RouterLink>
      </li>
      <li class="step">
        <h2>The configuration</h2>
        <p
          v-if="snippets.length === 0"
          class="step__text muted"
        >
          Shown once you have a token.
        </p>
        <template v-else>
          <div
            class="snippet-tabs"
            role="tablist"
          >
            <button
              v-for="snippet in snippets"
              :key="snippet.id"
              type="button"
              role="tab"
              class="snippet-tab"
              :aria-selected="shown?.id === snippet.id"
              @click="shownSnippet = snippet.id"
            >
              {{ snippet.title }}
            </button>
          </div>
          <pre
            v-if="shown"
            class="snippet"
          >{{ shown.text }}</pre>
          <button
            v-if="shown"
            type="button"
            class="btn btn--small"
            @click="copyText(shown.text)"
          >
            Copy configuration
          </button>
        </template>
      </li>
    </ol>
  </section>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.steps { list-style: none; counter-reset: step; margin: 0; padding: 0; max-width: 820px; }
.step { counter-increment: step; position: relative; padding: 0 0 20px 36px; }
.step::before {
  content: counter(step); position: absolute; left: 0; top: 0; width: 22px; height: 22px; border-radius: 50%;
  display: grid; place-items: center; font-size: 12px; font-weight: 700; background: var(--accent);
  color: var(--on-accent);
}
.step h2 { font-size: 15px; font-weight: 700; margin: 0 0 8px; }
.step__line { margin-bottom: 6px; font-size: 13px; }
.step__text { font-size: 13px; margin: 0 0 8px; }
.step__make { display: inline-block; text-decoration: none; }
.snippet-tabs { display: flex; gap: 2px; }
.snippet-tab {
  font: inherit; font-size: 12px; padding: 5px 10px; border: 1px solid var(--border); border-bottom: 0;
  border-radius: 5px 5px 0 0; background: var(--soft); color: var(--text-2); cursor: pointer;
}
.snippet-tab[aria-selected="true"] { background: var(--code-bg); color: var(--code-text); }
.snippet {
  background: var(--code-bg); color: var(--code-text); border-radius: 0 6px 6px 6px; padding: 10px; margin: 0 0 6px;
  overflow-x: auto; white-space: pre-wrap; word-break: break-all; font-size: 12px;
}
</style>
