<script setup lang="ts">
/**
 * Where a reader replaces their own password.
 *
 * A reader whose password was chosen by whoever created the account is brought here from every other
 * page and told why: until they have a password of their own, the server refuses them everything else.
 *
 * Replacing the password ends every session of the account, this one included, so the page leaves for
 * the sign-in page as a new document — nothing the application held in memory stays behind.
 *
 * The rule the server checks is shown under the new password before anything is typed, as the server
 * states it; a refusal is shown under the field it is about. An account from the identity provider has
 * no password here, and the page says where it is managed instead.
 */
import { computed, ref } from 'vue'
import { AccessRefused, replaceOwnPassword } from '../../adapters/http/accessClient'
import { engagementBase } from '../../adapters/http/apiAddress'
import { LOGIN_PATH, mustReplacePassword, useAccess } from '../composables/useAccess'
import { repeatedPasswordProblem } from '../lib/passwordForm'

const { state, principal, unencrypted, signOut } = useAccess()
const required = computed(() => state.value !== null && mustReplacePassword(state.value))
const rule = computed(() => state.value?.password_rule ?? null)
const elsewhere = computed(() => (principal.value?.profile?.origin === 'provider'
  ? (principal.value.profile.provider_label ?? principal.value.profile.provider ?? 'your identity provider')
  : null))

const current = ref('')
const password = ref('')
const repeated = ref('')
const failure = ref<string | null>(null)
/** The field the server's refusal is about: the current password, or the new one. */
const refusedField = ref<'current' | 'new' | null>(null)
const busy = ref(false)

const submit = async () => {
  failure.value = repeatedPasswordProblem(password.value, repeated.value)
  refusedField.value = failure.value === null ? null : 'new'
  if (failure.value !== null) return
  busy.value = true
  try {
    await replaceOwnPassword(current.value, password.value)
    window.location.assign(`${engagementBase()}${LOGIN_PATH}?reason=signed-out`)
  } catch (error) {
    failure.value = error instanceof AccessRefused ? error.message : 'The server could not be reached.'
    refusedField.value = error instanceof AccessRefused ? (error.field === 'current' ? 'current' : 'new') : null
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="change-password">
    <h1 class="change-password-title">
      Change your password
    </h1>

    <output
      v-if="required"
      class="change-password-required"
      data-testid="password-change-required"
    >
      <strong>Your password was set by someone else.</strong>
      Replace it with one only you know. Until you have, nothing else here is open to you.
    </output>
    <output
      v-if="unencrypted"
      class="change-password-warning"
    >
      <strong>Not encrypted.</strong>
      Use a password you use nowhere else.
    </output>

    <p
      v-if="elsewhere"
      class="change-password-note"
      data-testid="password-elsewhere"
    >
      Your password is managed by {{ elsewhere }}. Change it there.
    </p>
    <form
      v-else
      class="change-password-form"
      @submit.prevent="submit"
    >
      <input
        class="change-password-account"
        name="login"
        autocomplete="username"
        readonly
        tabindex="-1"
        aria-hidden="true"
        :value="principal?.login"
      >
      <label class="change-password-field">
        <span>Current password</span>
        <input
          v-model="current"
          name="current"
          type="password"
          autocomplete="current-password"
          required
          autofocus
          :aria-invalid="refusedField === 'current'"
        >
        <span
          v-if="failure && refusedField === 'current'"
          class="change-password-failure"
          role="alert"
        >{{ failure }}</span>
      </label>
      <label class="change-password-field">
        <span>New password</span>
        <input
          v-model="password"
          name="password"
          type="password"
          autocomplete="new-password"
          required
          :aria-invalid="refusedField === 'new'"
        >
        <span
          v-if="rule"
          class="change-password-rule"
          data-testid="password-rule"
        >Between {{ rule.minimum_length }} and {{ rule.maximum_length }} characters.</span>
        <span
          v-if="failure && refusedField === 'new'"
          class="change-password-failure"
          role="alert"
        >{{ failure }}</span>
      </label>
      <label class="change-password-field">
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
        v-if="failure && refusedField === null"
        class="change-password-failure"
        role="alert"
      >
        {{ failure }}
      </p>
      <p class="change-password-note">
        This signs you out everywhere; sign in again with the new password.
      </p>
      <button
        type="submit"
        class="change-password-submit"
        :disabled="busy"
      >
        {{ busy ? 'Changing…' : 'Change password' }}
      </button>
      <button
        v-if="required"
        type="button"
        class="change-password-logout"
        @click="signOut"
      >
        Sign out instead
      </button>
    </form>
  </div>
</template>

<style scoped>
.change-password { max-width: 360px; margin: 24px 0; font-size: 14px; line-height: 1.5; }
.change-password-title { font-size: 20px; font-weight: 700; margin: 0 0 16px; }
.change-password-required, .change-password-warning {
  display: block; margin: 0 0 16px; padding: 10px 12px; font-size: 13px;
  background: #7c2d12; color: #fed7aa; border-left: 3px solid #ea580c; border-radius: 4px;
}
.change-password-required strong, .change-password-warning strong { display: block; color: #fb923c; }
.change-password-form { display: flex; flex-direction: column; gap: 12px; }
.change-password-account { position: absolute; width: 1px; height: 1px; opacity: 0; pointer-events: none; }
.change-password-field { display: flex; flex-direction: column; gap: 4px; font-size: 13px; color: var(--text-2); }
.change-password-field input {
  padding: 8px 10px; font-size: 14px; color: var(--text); background: var(--bg);
  border: 1px solid var(--border); border-radius: 4px;
}
.change-password-failure { font-size: 13px; color: #dc2626; margin: 0; }
.change-password-note { font-size: 13px; color: var(--text-2); margin: 0; }
.change-password-rule { font-size: 12px; color: var(--muted); }
.change-password-submit {
  padding: 8px 12px; font-size: 14px; font-weight: 600; color: #fff; background: var(--accent);
  border: 0; border-radius: 4px; cursor: pointer;
}
.change-password-submit:disabled { opacity: 0.6; cursor: default; }
.change-password-logout {
  background: none; border: 0; padding: 0; color: inherit; text-decoration: underline; cursor: pointer;
  align-self: flex-start;
}
</style>
