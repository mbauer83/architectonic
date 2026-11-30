<script setup lang="ts">
/**
 * An MCP client asks to act for the reader; the reader allows or refuses it.
 *
 * The page shows what decides the answer: which client, **where the answer is sent**, which address of
 * this deployment it would use, and what it could do there. The host the answer goes to is what tells a
 * client from an imitation of it, so it is never left out. A client that is answered on the reader's own
 * machine is answered to whatever program listens there, and the page says so.
 *
 * The answer leaves the application: the server says where the browser goes next, and the browser goes.
 */
import { computed, nextTick, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { AccessRefused, answerOAuthAuthorization, readOAuthAuthorization } from '../../adapters/http/accessClient'
import type { OAuthAuthorization } from '../../domain/schemas/access'
import { useAccess } from '../composables/useAccess'

const route = useRoute()
const requestId = computed(() => (typeof route.query.request === 'string' ? route.query.request : ''))

const { principal } = useAccess()
const asked = ref<OAuthAuthorization | null>(null)
/** *Refuse* has the focus: a request nobody expected is answered no by pressing Enter. */
const refuseButton = ref<HTMLButtonElement | null>(null)
const failure = ref<string | null>(null)
const busy = ref(false)

const MEANING: Readonly<Record<string, string>> = {
  'arch:read': 'Read what you can read',
  'arch:write': 'Change what you can change',
  'arch:assurance': 'Use the assurance store as you can',
}
/** What it could do, the widest first: writing before reading. */
const ORDER: readonly string[] = ['arch:write', 'arch:assurance', 'arch:read']
const rank = (scope: string): number => (ORDER.includes(scope) ? ORDER.indexOf(scope) : ORDER.length)
const allowed = computed(() => [...(asked.value?.scopes ?? [])]
  .sort((a, b) => rank(a) - rank(b)).map((scope) => MEANING[scope] ?? scope))

const said = (error: unknown): string =>
  error instanceof AccessRefused ? error.message : 'The server could not be reached.'

onMounted(async () => {
  try {
    asked.value = await readOAuthAuthorization(requestId.value)
    await nextTick()
    refuseButton.value?.focus()
  } catch (error) {
    failure.value = said(error)
  }
})

const answer = async (approved: boolean) => {
  busy.value = true
  try {
    window.location.assign(await answerOAuthAuthorization(requestId.value, approved))
  } catch (error) {
    failure.value = said(error)
    busy.value = false
  }
}
</script>

<template>
  <div class="consent">
    <h1 class="consent-title">
      Allow access?
    </h1>
    <p
      v-if="failure"
      class="consent-failure"
      role="alert"
    >
      {{ failure }}
    </p>
    <template v-if="asked">
      <p>
        <strong data-testid="consent-client">{{ asked.client_name }}</strong> asks to act for
        <strong>{{ principal?.display_name ?? principal?.login }}</strong> at
        <code data-testid="consent-resource">{{ asked.resource }}</code>.
      </p>
      <p class="consent-id">
        Client id <code data-testid="consent-client-id">{{ asked.client_id }}</code>
      </p>
      <ul data-testid="consent-scopes">
        <li
          v-for="line in allowed"
          :key="line"
        >
          {{ line }}
        </li>
      </ul>
      <p>
        It never administers this deployment, and it reaches nothing you cannot reach yourself.
      </p>
      <p>
        The answer is sent to <code data-testid="consent-redirect">{{ asked.redirect_host }}</code>.
        <span
          v-if="asked.to_this_machine_only"
          data-testid="consent-loopback"
        >
          That is this computer: whichever program is listening there receives it. Allow this only if
          you started the client yourself just now.
        </span>
      </p>
      <div class="consent-actions">
        <button
          type="button"
          :disabled="busy"
          data-testid="consent-allow"
          @click="answer(true)"
        >
          Allow
        </button>
        <button
          ref="refuseButton"
          type="button"
          :disabled="busy"
          data-testid="consent-refuse"
          @click="answer(false)"
        >
          Refuse
        </button>
      </div>
    </template>
  </div>
</template>

<style scoped>
.consent { max-width: 520px; margin: 64px auto; }
.consent-title { font-size: 1.4rem; margin-bottom: 16px; }
.consent-failure { color: var(--color-danger, #b00020); }
.consent-actions { display: flex; gap: 12px; margin-top: 20px; }
.consent-id { font-size: 12px; color: var(--muted); }
</style>
