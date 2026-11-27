<script setup lang="ts">
/**
 * The login page of a deployment that serves accounts.
 *
 * Over plain HTTP it says, before anything is typed, that the connection is not encrypted and that the
 * password must not be one used elsewhere: the password crosses the network as typed. Over HTTPS it
 * says nothing of the kind. Which of the two this deployment is comes from the server's settings, read
 * with the access state, never from the address bar.
 *
 * A failure reads the same whatever caused it; the server does not say, and neither does this page.
 */
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { AccessRefused } from '../../adapters/http/accessClient'
import { useAccess } from '../composables/useAccess'
import { returnPathAfterLogin } from '../lib/returnPath'

const { unencrypted, signIn } = useAccess()
const router = useRouter()
const route = useRoute()

const login = ref('')
const password = ref('')
const failure = ref<string | null>(null)
const busy = ref(false)

const submit = async () => {
  busy.value = true
  failure.value = null
  try {
    await signIn(login.value, password.value)
    password.value = ''
    await router.replace(returnPathAfterLogin(route.query.next))
  } catch (error) {
    failure.value = error instanceof AccessRefused ? error.message : 'The server could not be reached.'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="login">
    <h1 class="login-title">
      Log in
    </h1>

    <output
      v-if="unencrypted"
      class="login-warning"
      data-testid="unencrypted-warning"
    >
      <strong>This connection is not encrypted.</strong>
      What you type here crosses the network as it is. Use a password you use nowhere else.
    </output>

    <form
      class="login-form"
      @submit.prevent="submit"
    >
      <label class="login-field">
        <span>Name</span>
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
        {{ busy ? 'Logging in…' : 'Log in' }}
      </button>
    </form>
  </div>
</template>

<style scoped>
.login { max-width: 360px; margin: 64px auto; }
.login-title { font-size: 20px; font-weight: 700; margin: 0 0 16px; }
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
