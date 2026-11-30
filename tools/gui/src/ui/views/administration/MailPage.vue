<script setup lang="ts">
/**
 * Deployment › E-mail: whether mail is sent — and, when it is not, that password links are shown to the
 * administrator who asks for one — and how long those links stay usable. Each validity is edited within
 * its range; a value outside it is refused on its field with the range named, and *Use the setting* goes
 * back to the deployment's settings file.
 */
import { onMounted, ref } from 'vue'
import { AccessRefused } from '../../../adapters/http/accessClient'
import { readDeployment, readLinkValidity, replaceLinkValidity } from '../../../adapters/http/adminAccessClient'
import type { LinkValidity, PasswordLinkValidity } from '../../../domain/schemas/accessAdministration'
import { shownWhen } from '../../../domain/posixTime'
import { useAdministrationNames } from '../../composables/useAdministrationNames'

const names = useAdministrationNames()
const mailOn = ref<boolean | null>(null)
const validity = ref<PasswordLinkValidity | null>(null)
const resetMinutes = ref<number | null>(null)
const invitationHours = ref<number | null>(null)
const failure = ref<{ field: string | null, message: string } | null>(null)
const saved = ref(false)

const take = (read: PasswordLinkValidity): void => {
  validity.value = read
  resetMinutes.value = read.reset.value
  invitationHours.value = read.invitation.value
}
const said = (error: unknown) => (error instanceof AccessRefused
  ? { field: error.field, message: error.message } : { field: null, message: 'The server could not be reached.' })
const errorOn = (field: string): string | null => (failure.value?.field === field ? failure.value.message : null)
const stated = (link: LinkValidity): string => (link.changed_at === null
  ? 'as the settings file says'
  : `set ${shownWhen(link.changed_at)} by ${names.nameOf(link.changed_by ?? '')};`
    + ` the settings file says ${link.setting}`)

const save = async (back = false): Promise<void> => {
  failure.value = null
  saved.value = false
  try {
    take(await replaceLinkValidity(back
      ? { reset_minutes: null, invitation_hours: null }
      : { reset_minutes: resetMinutes.value, invitation_hours: invitationHours.value }))
    saved.value = true
  } catch (error) {
    failure.value = said(error)
  }
}

onMounted(async () => {
  const [settings, links] = await Promise.allSettled([readDeployment(), readLinkValidity(), names.load()])
  if (settings.status === 'fulfilled') mailOn.value = settings.value.mail_configured
  if (links.status === 'fulfilled') take(links.value)
  else failure.value = said(links.reason)
})
</script>

<template>
  <div class="mail">
    <h1 class="page-title">
      E-mail
    </h1>
    <p
      v-if="mailOn !== null"
      class="notice"
      :class="{ 'notice--warn': !mailOn }"
      data-testid="mail-state"
    >
      {{ mailOn
        ? 'Mail is sent: password links and invitations go to the account’s address.'
        : 'No mail is sent. A password link is shown once to the administrator who asks for it, to pass on.' }}
    </p>
    <form
      v-if="validity"
      class="card form mail__validity"
      data-testid="link-validity"
      @submit.prevent="save()"
    >
      <h2 class="section-title mail__title">
        How long a link stays usable
      </h2>
      <label class="field">
        <span>A reset link, in minutes</span>
        <input
          v-model.number="resetMinutes"
          name="reset_minutes"
          type="number"
          :aria-invalid="errorOn('reset_minutes') !== null"
        >
        <span class="field-hint">{{ validity.reset.minimum }}–{{ validity.reset.maximum }} minutes;
          {{ stated(validity.reset) }}.</span>
        <span
          v-if="errorOn('reset_minutes')"
          class="field-error"
          role="alert"
        >{{ errorOn('reset_minutes') }}</span>
      </label>
      <label class="field">
        <span>An invitation, in hours</span>
        <input
          v-model.number="invitationHours"
          name="invitation_hours"
          type="number"
          :aria-invalid="errorOn('invitation_hours') !== null"
        >
        <span class="field-hint">{{ validity.invitation.minimum }}–{{ validity.invitation.maximum }} hours;
          {{ stated(validity.invitation) }}.</span>
        <span
          v-if="errorOn('invitation_hours')"
          class="field-error"
          role="alert"
        >{{ errorOn('invitation_hours') }}</span>
      </label>
      <p
        v-if="failure && failure.field !== 'reset_minutes' && failure.field !== 'invitation_hours'"
        class="field-error"
        role="alert"
      >
        {{ failure.message }}
      </p>
      <p
        v-if="saved"
        class="field-hint"
        role="status"
      >
        Saved. Links issued before keep their end.
      </p>
      <div class="actions">
        <button
          type="submit"
          class="btn btn--primary"
        >
          Save
        </button>
        <button
          type="button"
          class="btn"
          @click="save(true)"
        >
          Use the settings file
        </button>
      </div>
    </form>
  </div>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.mail { display: flex; flex-direction: column; gap: 12px; max-width: 760px; }
.mail__title { margin-top: 0; }
</style>
