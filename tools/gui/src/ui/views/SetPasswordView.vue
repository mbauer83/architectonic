<script setup lang="ts">
/**
 * The page a password link leads to: its reader chooses the password of the link's account.
 *
 * The link's secret is the fragment of the address, which a browser sends to no server. This page takes
 * it from there and removes it from the address at once, so it is not left in the address bar or carried
 * by a later navigation. It asks the server whose password the link sets, and says so before anything is
 * typed. A link that is unknown, used or expired reads the same: the server does not say which.
 *
 * Setting the password logs nobody in. The reader goes on to the login page and uses what they chose.
 */
import { computed, onMounted, ref } from 'vue'
import { AccessRefused, readPasswordLink, setPasswordByLink } from '../../adapters/http/accessClient'
import type { PasswordLink } from '../../domain/schemas/access'
import { LOGIN_PATH, useAccess } from '../composables/useAccess'
import { repeatedPasswordProblem } from '../lib/passwordForm'

const { unencrypted, state } = useAccess()
const rule = computed(() => state.value?.password_rule ?? null)

const secret = ref('')
const link = ref<PasswordLink | null>(null)
const greeting = computed(() =>
  link.value?.kind === 'invite' ? 'Choose the password for your new account' : 'Choose a new password for the account')
const stage = ref<'reading' | 'usable' | 'unusable' | 'unreachable' | 'done'>('reading')
const password = ref('')
const repeated = ref('')
const failure = ref<string | null>(null)
const busy = ref(false)

onMounted(async () => {
  secret.value = window.location.hash.slice(1)
  const withoutIt = window.location.pathname + window.location.search
  if (secret.value) window.history.replaceState(window.history.state, '', withoutIt)
  if (!secret.value) {
    stage.value = 'unusable'
    return
  }
  try {
    link.value = await readPasswordLink(secret.value)
    stage.value = 'usable'
  } catch (error) {
    stage.value = error instanceof AccessRefused ? 'unusable' : 'unreachable'
  }
})

const submit = async () => {
  failure.value = repeatedPasswordProblem(password.value, repeated.value)
  if (failure.value !== null) return
  busy.value = true
  try {
    await setPasswordByLink(secret.value, password.value)
    password.value = ''
    repeated.value = ''
    secret.value = ''
    stage.value = 'done'
  } catch (error) {
    if (error instanceof AccessRefused && error.status === 404) stage.value = 'unusable'
    else failure.value = error instanceof AccessRefused ? error.message : 'The server could not be reached.'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="set-password">
    <h1 class="set-password-title">
      Set your password
    </h1>

    <output
      v-if="unencrypted"
      class="set-password-warning"
      data-testid="unencrypted-warning"
    >
      <strong>This connection is not encrypted.</strong>
      What you type here crosses the network as it is. Use a password you use nowhere else.
    </output>

    <p v-if="stage === 'reading'">
      Checking the link…
    </p>
    <p
      v-else-if="stage === 'unusable'"
      role="alert"
      data-testid="link-unusable"
    >
      This link cannot be used. It may have been used already or have run out. Ask for a new one.
    </p>
    <p
      v-else-if="stage === 'unreachable'"
      role="alert"
    >
      The server could not be reached. Open the link again in a moment.
    </p>
    <div
      v-else-if="stage === 'done'"
      data-testid="password-set"
    >
      <p>Your password is set. Every earlier session and token of the account has ended.</p>
      <RouterLink :to="LOGIN_PATH">
        Sign in
      </RouterLink>
    </div>
    <form
      v-else
      class="set-password-form"
      @submit.prevent="submit"
    >
      <p data-testid="link-account">
        {{ greeting }}
        <strong>{{ link?.login }}</strong>.
      </p>
      <!-- For the browser's password manager: which account the new password belongs to. -->
      <input
        class="set-password-account"
        name="login"
        autocomplete="username"
        readonly
        tabindex="-1"
        aria-hidden="true"
        :value="link?.login"
      >
      <label class="set-password-field">
        <span>New password</span>
        <input
          v-model="password"
          name="password"
          type="password"
          autocomplete="new-password"
          required
          autofocus
        >
        <span
          v-if="rule"
          class="set-password-rule"
          data-testid="password-rule"
        >Between {{ rule.minimum_length }} and {{ rule.maximum_length }} characters.</span>
      </label>
      <label class="set-password-field">
        <span>The same again</span>
        <input
          v-model="repeated"
          name="repeated"
          type="password"
          autocomplete="new-password"
          required
        >
      </label>
      <p
        v-if="failure"
        class="set-password-failure"
        role="alert"
      >
        {{ failure }}
      </p>
      <button
        type="submit"
        class="set-password-submit"
        :disabled="busy"
      >
        {{ busy ? 'Setting…' : 'Set password' }}
      </button>
    </form>
  </div>
</template>

<style scoped>
.set-password { max-width: 360px; margin: 64px auto; font-size: 14px; line-height: 1.5; }
.set-password-title { font-size: 20px; font-weight: 700; margin: 0 0 16px; }
.set-password-warning {
  display: block; margin: 0 0 16px; padding: 10px 12px; font-size: 13px; line-height: 1.5;
  background: #7c2d12; color: #fed7aa; border-left: 3px solid #ea580c; border-radius: 4px;
}
.set-password-warning strong { display: block; color: #fb923c; }
.set-password-form { display: flex; flex-direction: column; gap: 12px; }
.set-password-form p { margin: 0; }
.set-password-account { position: absolute; width: 1px; height: 1px; opacity: 0; pointer-events: none; }
.set-password-field { display: flex; flex-direction: column; gap: 4px; font-size: 13px; color: var(--text-2); }
.set-password-field input {
  padding: 8px 10px; font-size: 14px; color: var(--text); background: var(--bg);
  border: 1px solid var(--border); border-radius: 4px;
}
.set-password-failure { font-size: 13px; color: #dc2626; }
.set-password-submit {
  padding: 8px 12px; font-size: 14px; font-weight: 600; color: #fff; background: var(--accent);
  border: 0; border-radius: 4px; cursor: pointer;
}
.set-password-submit:disabled { opacity: 0.6; cursor: default; }
.set-password-rule { font-size: 12px; color: var(--muted); }
</style>
