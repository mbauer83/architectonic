<script setup lang="ts">
/**
 * Who the server thinks you are: your name, your address, where the account comes from, when it ends,
 * your groups and the roles you hold here. A local account edits its name in place — Enter saves,
 * Escape leaves it as it was; an account from the identity provider takes its name and address from it.
 */
import { computed, nextTick, ref } from 'vue'
import { useAccess, adoptAccessState } from '../../composables/useAccess'
import { AccessRefused, renameSelf } from '../../../adapters/http/accessClient'
import { rolesHere } from '../../../domain/accessRoles'
import { shownDay } from '../../../domain/posixTime'

const { state, principal } = useAccess()
const roles = computed(() => (state.value === null ? [] : rolesHere(state.value)))
const profile = computed(() => principal.value?.profile ?? null)
const local = computed(() => profile.value?.origin !== 'provider')
const provider = computed(() => profile.value?.provider_label ?? profile.value?.provider ?? 'the identity provider')

const editing = ref(false)
const draft = ref('')
const failure = ref<string | null>(null)
const field = ref<HTMLInputElement | null>(null)

const edit = async (): Promise<void> => {
  draft.value = principal.value?.display_name ?? ''
  failure.value = null
  editing.value = true
  await nextTick()
  field.value?.focus()
}

const save = async (): Promise<void> => {
  const name = draft.value.trim()
  try {
    adoptAccessState(await renameSelf(name === '' ? null : name))
    editing.value = false
  } catch (error) {
    failure.value = error instanceof AccessRefused ? error.message : 'The server could not be reached.'
  }
}
</script>

<template>
  <section
    class="card profile"
    data-testid="profile"
  >
    <dl class="facts">
      <dt>Name</dt>
      <dd>
        <form
          v-if="editing"
          class="profile__edit"
          @submit.prevent="save"
        >
          <input
            ref="field"
            v-model="draft"
            class="input"
            aria-label="Name"
            maxlength="200"
            @keydown.esc="editing = false"
          >
          <button
            type="submit"
            class="btn btn--primary btn--small"
          >
            Save
          </button>
          <button
            type="button"
            class="btn btn--small"
            @click="editing = false"
          >
            Cancel
          </button>
          <p
            v-if="failure"
            class="field-error"
            role="alert"
          >
            {{ failure }}
          </p>
        </form>
        <button
          v-else-if="local"
          type="button"
          class="profile__name"
          title="Change your name"
          @click="edit"
        >
          {{ principal?.display_name ?? 'none yet' }}
        </button>
        <span v-else>{{ principal?.display_name ?? '—' }}</span>
      </dd>
      <dt>E-mail</dt>
      <dd>
        {{ profile?.email ?? 'none' }}
        <span
          v-if="local && profile?.email"
          class="muted"
        >· you sign in with it</span>
      </dd>
      <template v-if="principal?.login && principal.login !== profile?.email">
        <dt>Signs in as</dt>
        <dd>{{ principal.login }}</dd>
      </template>
      <dt>Account</dt>
      <dd data-testid="profile-origin">
        {{ local ? 'local, with a password' : `from ${provider}; your name and address come from it` }}
      </dd>
      <dt>Ends</dt>
      <dd>{{ profile?.expires_at == null ? 'no end' : shownDay(profile.expires_at) }}</dd>
      <dt>Groups</dt>
      <dd>
        <span
          v-if="(profile?.groups.length ?? 0) === 0"
          class="muted"
        >none</span>
        <span
          v-for="group in profile?.groups ?? []"
          :key="group.id"
          class="profile__group"
        >{{ group.name }}<span class="muted">{{ group.source === 'provider' ? ' · from the provider' : '' }}{{
          group.expires_at === null ? '' : ` · until ${shownDay(group.expires_at)}` }}</span></span>
      </dd>
      <dt>Roles here</dt>
      <dd>
        <span
          v-if="roles.length === 0"
          class="muted"
        >none</span>
        <span
          v-for="held in roles"
          :key="held.key"
          class="chip profile__role"
        >{{ held.role }}<template v-if="held.place"> · {{ held.place }}</template></span>
      </dd>
    </dl>
  </section>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.profile { max-width: 620px; }
.profile__name {
  font: inherit; color: var(--text); background: none; border: 0; padding: 0; cursor: text;
  border-bottom: 1px dashed var(--border-strong);
}
.profile__edit { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.profile__role { margin-right: 4px; }
.profile__group { display: block; }
</style>
