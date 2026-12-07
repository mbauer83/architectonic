<script setup lang="ts">
import { apiUrl, engagementBase } from '../../adapters/http/apiAddress'
/**
 * The login page of a deployment that serves accounts.
 *
 * Over plain HTTP it says, before anything is typed, that the connection is not encrypted and that the
 * password must not be one used elsewhere: the password crosses the network as typed. Over HTTPS it
 * says nothing of the kind. Which of the two this deployment is comes from the server's settings, read
 * with the access state, never from the address bar.
 *
 * A failure reads the same whatever caused it; the server does not say, and neither does this page.
 *
 * Where the deployment has an identity provider, the page offers it first. That login is a visit to the
 * provider and back, so it is a link the browser follows, not a request this page makes. The password
 * form stays for everyone where the deployment keeps passwords, and behind a link where it keeps them
 * for its break-glass accounts only.
 *
 * A reader who has forgotten their password asks for a reset by name. What the page then says depends
 * only on whether the deployment sends such links by mail — never on whether the name is an account,
 * which the server does not say either.
 */
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { refusalMessage, requestPasswordReset } from '../../adapters/http/accessClient'
import { useAccess } from '../composables/useAccess'
import { returnPathAfterLogin } from '../lib/returnPath'

const { unencrypted, signIn, state } = useAccess()
const router = useRouter()
const route = useRoute()

const provider = computed(() => state.value?.sso ?? null)
const singleSignOnAddress = computed(() => {
  const onward = returnPathAfterLogin(route.query.next)
  // The provider's way back is an address of the deployment, so it names the engagement itself.
  return apiUrl(`/api/access/sso/login?next=${encodeURIComponent(engagementBase() + onward)}`)
})
const providerRefused = computed(() => route.query.sso === 'refused')
/** Why the page is shown, in one line: the reader signed out, their session ended, or they arrived. */
const WHY: Readonly<Record<string, string>> = {
  'signed-out': 'Signed out.',
  ended: 'Your session ended. Sign in again.',
}
const why = computed(() => {
  const reason = route.query.reason
  return typeof reason === 'string' ? (WHY[reason] ?? null) : null
})
const askedForPassword = ref(false)
const passwordOffered = computed(() =>
  provider.value === null || provider.value.password_login_for_everyone || askedForPassword.value)

const login = ref('')
const password = ref('')
const failure = ref<string | null>(null)
const busy = ref(false)

const resetAsked = ref<'no' | 'asking' | 'mail' | 'none' | 'refused'>('no')
/** Why the reset was not asked: the server's own words where it answered, as a limit reached does. */
const resetRefusal = ref('')
const askForReset = async () => {
  if (!login.value.trim()) {
    resetAsked.value = 'no'
    failure.value = 'Type your e-mail address first; the link is for that account.'
    return
  }
  failure.value = null
  resetAsked.value = 'asking'
  try {
    resetAsked.value = await requestPasswordReset(login.value)
  } catch (error) {
    resetRefusal.value = refusalMessage(error)
    resetAsked.value = 'refused'
  }
}

const submit = async () => {
  busy.value = true
  failure.value = null
  try {
    await signIn(login.value, password.value)
    password.value = ''
    await router.replace(returnPathAfterLogin(route.query.next))
  } catch (error) {
    failure.value = refusalMessage(error)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="login">
    <h1 class="login-title">
      Sign in
    </h1>
    <p
      v-if="why"
      class="login-why"
      data-testid="sign-in-reason"
    >
      {{ why }}
    </p>

    <output
      v-if="unencrypted"
      class="login-warning"
      data-testid="unencrypted-warning"
    >
      <strong>Not encrypted.</strong>
      Use a password you use nowhere else.
    </output>

    <p
      v-if="providerRefused"
      class="login-failure"
      role="alert"
      data-testid="sso-refused"
    >
      The single sign-on did not complete. Try again, or ask an administrator if it keeps happening.
    </p>
    <a
      v-if="provider"
      class="login-sso"
      data-testid="sso-login"
      :href="singleSignOnAddress"
    >
      Sign in with {{ provider.label }}
    </a>
    <button
      v-if="provider && !passwordOffered"
      type="button"
      class="login-local"
      @click="askedForPassword = true"
    >
      Sign in with a password instead
    </button>

    <form
      v-if="passwordOffered"
      class="login-form"
      @submit.prevent="submit"
    >
      <label class="login-field">
        <span>E-mail</span>
        <input
          v-model="login"
          name="login"
          autocomplete="username"
          required
          autofocus
        >
      </label>
      <label class="login-field">
        <span>Password</span>
        <input
          v-model="password"
          name="password"
          type="password"
          autocomplete="current-password"
          required
        >
      </label>
      <p
        v-if="failure"
        class="login-failure"
        role="alert"
      >
        {{ failure }}
      </p>
      <button
        type="submit"
        class="login-submit"
        :disabled="busy"
      >
        {{ busy ? 'Signing in…' : 'Sign in' }}
      </button>
      <button
        type="button"
        class="login-local"
        data-testid="forgot-password"
        :disabled="resetAsked === 'asking'"
        @click="askForReset"
      >
        Forgot your password?
      </button>
      <output
        v-if="resetAsked === 'mail'"
        class="login-reset"
        data-testid="reset-asked"
      >
        If that address has an account, a link is on its way. It works once, for a limited time.
      </output>
      <output
        v-else-if="resetAsked === 'none'"
        class="login-reset"
        data-testid="reset-asked"
      >
        Ask an administrator for a password link.
      </output>
      <output
        v-else-if="resetAsked === 'refused'"
        class="login-reset"
        data-testid="reset-asked"
      >
        {{ resetRefusal }}
      </output>
    </form>
  </div>
</template>

<style scoped>
.login-sso {
  display: block; margin: 16px 0; padding: 10px 12px; text-align: center;
  border: 1px solid currentColor; border-radius: 4px; text-decoration: none; font-weight: 600;
}
.login-local {
  background: none; border: 0; padding: 0; color: inherit; text-decoration: underline; cursor: pointer;
}
.login-local { align-self: flex-start; font-size: 13px; }
.login-reset { display: block; font-size: 13px; line-height: 1.5; color: var(--text-2); }
.login { max-width: 360px; margin: 64px auto; }
.login-title { font-size: 20px; font-weight: 700; margin: 0 0 16px; }
.login-why {
  margin: 0 0 16px; padding: 8px 12px; font-size: 13px; background: var(--soft); border: 1px solid var(--border);
  border-radius: 4px;
}
.login-warning {
  display: block; margin: 0 0 16px; padding: 10px 12px; font-size: 13px; line-height: 1.5;
  background: #7c2d12; color: #fed7aa; border-left: 3px solid #ea580c; border-radius: 4px;
}
.login-warning strong { display: block; color: #fb923c; }
.login-form { display: flex; flex-direction: column; gap: 12px; }
.login-field { display: flex; flex-direction: column; gap: 4px; font-size: 13px; color: var(--text-2); }
.login-field input {
  padding: 8px 10px; font-size: 14px; color: var(--text); background: var(--bg);
  border: 1px solid var(--border); border-radius: 4px;
}
.login-failure { font-size: 13px; color: #dc2626; margin: 0; }
.login-submit {
  padding: 8px 12px; font-size: 14px; font-weight: 600; color: #fff; background: var(--accent);
  border: 0; border-radius: 4px; cursor: pointer;
}
.login-submit:disabled { opacity: 0.6; cursor: default; }
</style>
