<script setup lang="ts">
/**
 * How far the assurance store is read over plain HTTP: the level in force, who stated it and when, and
 * the control that states another. Raising it is confirmed first, naming what it costs: the content up to
 * the new level crosses the network in cleartext. *Use the default* goes back to TLP:GREEN.
 */
import { computed, onMounted, ref } from 'vue'
import { refusalMessage } from '../../../adapters/http/accessClient'
import { readAssuranceTransport, replaceAssuranceTransport } from '../../../adapters/http/adminAccessClient'
import type { AssuranceTransport } from '../../../domain/schemas/accessAdministration'
import { shownWhen } from '../../../domain/posixTime'
import { useAdministrationNames } from '../../composables/useAdministrationNames'
import { TLP_LEVELS, canonicalTlp, tlpRank } from '../tlp'
import ConfirmDialog from '../ConfirmDialog.vue'

const names = useAdministrationNames()
const transport = ref<AssuranceTransport | null>(null)
const chosen = ref<string>('')
const failure = ref<string | null>(null)
const saved = ref(false)
const busy = ref(false)
/** The level a confirmation is being asked for: a string, or null for the default. */
const confirming = ref<{ readonly level: string | null } | null>(null)

const take = (read: AssuranceTransport): void => {
  transport.value = read
  chosen.value = canonicalTlp(read.level)
}

const stated = computed(() => {
  const read = transport.value
  if (read === null) return ''
  return read.changed_at === null
    ? `The default, ${read.default}.`
    : `Set ${shownWhen(read.changed_at)} by ${names.nameOf(read.changed_by ?? '')}; the default is ${read.default}.`
})

const resulting = (level: string | null): string => level ?? transport.value?.default ?? ''
const raises = (level: string | null): boolean =>
  transport.value !== null && tlpRank(resulting(level)) > tlpRank(transport.value.level)

const state = async (level: string | null): Promise<void> => {
  confirming.value = null
  failure.value = null
  saved.value = false
  busy.value = true
  try {
    take(await replaceAssuranceTransport(level))
    saved.value = true
  } catch (error) {
    failure.value = refusalMessage(error)
  } finally {
    busy.value = false
  }
}

const ask = (level: string | null): void => {
  if (raises(level)) confirming.value = { level }
  else void state(level)
}

const confirmed = (): void => {
  if (confirming.value !== null) void state(confirming.value.level)
}

onMounted(async () => {
  const [read] = await Promise.allSettled([readAssuranceTransport(), names.load()])
  if (read.status === 'fulfilled') take(read.value)
  else failure.value = refusalMessage(read.reason)
})
</script>

<template>
  <section
    class="card form transport"
    data-testid="assurance-transport"
  >
    <h2 class="section-title transport__title">
      Over plain HTTP
    </h2>
    <template v-if="transport">
      <p class="transport__level">
        Over plain HTTP, content above
        <strong data-testid="transport-level">{{ canonicalTlp(transport.level) }}</strong> is not
        served, whatever a person’s clearance.
      </p>
      <p class="field-hint">
        {{ stated }}
      </p>
      <p
        v-if="!transport.applies"
        class="notice"
        data-testid="transport-not-applied"
      >
        This deployment is not served over plain HTTP now, so the level does not hold.
      </p>
      <label class="field">
        <span>Most sensitive level served over plain HTTP</span>
        <select
          v-model="chosen"
          name="level"
        >
          <option
            v-for="level in TLP_LEVELS"
            :key="level"
            :value="level"
          >{{ level }}</option>
        </select>
      </label>
      <div class="actions">
        <button
          type="button"
          class="btn btn--primary"
          :disabled="busy || chosen === canonicalTlp(transport.level)"
          @click="ask(chosen)"
        >
          Save
        </button>
        <button
          type="button"
          class="btn"
          :disabled="busy || transport.changed_at === null"
          @click="ask(null)"
        >
          Use the default
        </button>
      </div>
    </template>
    <p
      v-if="failure"
      class="field-error"
      role="alert"
    >
      {{ failure }}
    </p>
    <p
      v-if="saved"
      class="field-hint"
      role="status"
    >
      Saved. It holds from the next request.
    </p>
    <ConfirmDialog
      v-if="confirming"
      :title="`Serve up to ${resulting(confirming.level)} over plain HTTP?`"
      :confirm-label="`Raise to ${resulting(confirming.level)}`"
      destructive
      :busy="busy"
      @cancel="confirming = null"
      @confirm="confirmed"
    >
      <p>
        Content up to {{ canonicalTlp(resulting(confirming.level)) }} will cross the network in cleartext.
        Anyone who can
        watch the network between a reader and this server can read it. Serve the deployment over HTTPS instead
        where you can.
      </p>
    </ConfirmDialog>
  </section>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.transport { max-width: 640px; }
.transport__title { margin-top: 0; }
.transport__level { margin: 0; font-size: 13px; }
</style>
