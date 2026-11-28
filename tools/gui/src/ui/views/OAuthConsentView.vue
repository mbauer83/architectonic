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
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { AccessRefused, answerOAuthAuthorization, readOAuthAuthorization } from '../../adapters/http/accessClient'
import type { OAuthAuthorization } from '../../domain/schemas/access'

const route = useRoute()
const requestId = computed(() => (typeof route.query.request === 'string' ? route.query.request : ''))

const asked = ref<OAuthAuthorization | null>(null)
const failure = ref<string | null>(null)
const busy = ref(false)

const MEANING: Readonly<Record<string, string>> = {
  'arch:read': 'Read what you can read',
  'arch:write': 'Change what you can change',
  'arch:assurance': 'Use the assurance store as you can',
}
const allowed = computed(() => (asked.value?.scopes ?? []).map((scope) => MEANING[scope] ?? scope))

const said = (error: unknown): string =>
  error instanceof AccessRefused ? error.message : 'The server could not be reached.'

onMounted(async () => {
  try {
    asked.value = await readOAuthAuthorization(requestId.value)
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
        <strong data-testid="consent-client">{{ asked.client_name }}</strong> asks to act for you at
        <code data-testid="consent-resource">{{ asked.resource }}</code>.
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
</style>
