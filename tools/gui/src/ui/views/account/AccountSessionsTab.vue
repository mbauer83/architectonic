<script setup lang="ts">
/**
 * Where you are signed in: each of your sessions, this browser first. One can be ended; *Sign out
 * everywhere* ends them all, this one too, and leaves your access tokens working.
 */
import { computed, onMounted, ref } from 'vue'
import { AccessRefused, endOtherSessions, endSession, listSessions } from '../../../adapters/http/accessClient'
import type { Session } from '../../../domain/schemas/access'
import { shownWhen } from '../../../domain/posixTime'
import { useAccess } from '../../composables/useAccess'
import ConfirmDialog from '../../components/ConfirmDialog.vue'

const { signOut } = useAccess()
const sessions = ref<readonly Session[]>([])
const failure = ref<string | null>(null)
const confirming = ref(false)

const ordered = computed(() => [...sessions.value].sort((a, b) =>
  Number(b.current) - Number(a.current) || b.last_seen_at - a.last_seen_at))

const attempt = async (act: () => Promise<void>): Promise<void> => {
  failure.value = null
  try {
    await act()
  } catch (error) {
    failure.value = error instanceof AccessRefused ? error.message : 'The server could not be reached.'
  }
}

const load = () => attempt(async () => { sessions.value = await listSessions() })
const end = (session: Session) => attempt(async () => {
  await endSession(session.id)
  await load()
})
const everywhere = () => attempt(async () => {
  await endOtherSessions()
  await signOut()
})

onMounted(load)
</script>

<template>
  <section data-testid="sessions">
    <div class="actions sessions__head">
      <p class="page-lead">
        Where you are signed in. Ending a session signs that browser out.
      </p>
      <button
        type="button"
        class="btn"
        @click="confirming = true"
      >
        Sign out everywhere
      </button>
    </div>
    <p
      v-if="failure"
      class="notice notice--danger"
      role="alert"
    >
      {{ failure }}
    </p>
    <ul class="card sessions">
      <li
        v-for="session in ordered"
        :key="session.id"
        class="sessions__row"
      >
        <span>
          <strong>{{ session.current ? 'This browser' : 'Another browser' }}</strong>
          <span class="muted"> · signed in {{ shownWhen(session.created_at) }} · last active
            {{ shownWhen(session.last_seen_at) }}</span>
        </span>
        <button
          v-if="!session.current"
          type="button"
          class="btn btn--small"
          @click="end(session)"
        >
          End it
        </button>
      </li>
    </ul>
    <ConfirmDialog
      v-if="confirming"
      title="Sign out everywhere?"
      :confirm-label="`End ${sessions.length} ${sessions.length === 1 ? 'session' : 'sessions'}`"
      destructive
      @cancel="confirming = false"
      @confirm="everywhere"
    >
      <p>
        Every browser signed in as you is signed out, this one too. Your access tokens keep working;
        revoke them under Access tokens.
      </p>
    </ConfirmDialog>
  </section>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.sessions__head { justify-content: space-between; }
.sessions__head .page-lead { margin: 0; }
.sessions { list-style: none; margin: 12px 0 0; padding: 0; max-width: 760px; }
.sessions__row {
  display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 10px 16px;
  font-size: 13px; border-bottom: 1px solid var(--hair);
}
.sessions__row:last-child { border-bottom: 0; }
</style>
