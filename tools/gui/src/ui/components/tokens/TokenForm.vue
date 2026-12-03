<script setup lang="ts">
/**
 * Making a personal access token: a name, where it reaches, what it may do and how long it lives. The
 * line above the button restates the reach in words before anything is made, and a refusal is shown on
 * the field it is about — a lifetime past the deployment's limit names the limit.
 */
import { computed, ref } from 'vue'
import { AccessRefused, createToken, type TokenRequest } from '../../../adapters/http/accessClient'
import type { MintedToken } from '../../../domain/schemas/access'
import { spacesPhrase } from '../../../domain/accessTokens'

const props = defineProps<{
  /** The engagements the caller reads, to choose from; the first is the page's own. */
  engagements: readonly string[]
  /** The spaces the caller reads, to narrow the token to; with none there is nothing to narrow. */
  spaces: readonly string[]
  /** A token to start from, for a replacement. */
  startFrom?: TokenRequest | null
}>()
const emit = defineEmits<{ made: [minted: MintedToken], cancel: [] }>()

const start = props.startFrom
const name = ref(start?.name ?? '')
const places = ref<string[]>([...(start?.engagements ?? props.engagements.slice(0, 1))])
const within = ref<string[]>([...(start?.spaces ?? [])])
const write = ref(start?.write ?? false)
const assurance = ref(start?.assurance ?? false)
const destructive = ref(start?.destructive ?? false)
const lifetimeDays = ref(start?.lifetime_days ?? 30)
const failure = ref<{ field: string | null, message: string } | null>(null)
const busy = ref(false)

/** A replacement keeps the spaces of the token it replaces, whether or not the caller still reads them. */
const offered = computed(() =>
  [...new Set([...props.spaces, ...(start?.spaces ?? [])])].sort((a, b) => a.localeCompare(b)))

const summary = computed(() => {
  const engagements = places.value.length === 0 ? 'no engagement' : places.value.join(', ')
  const where = within.value.length === 0 ? engagements : `${engagements} (${spacesPhrase(within.value)})`
  const may = [write.value ? 'reads and writes' : 'reads', assurance.value ? 'reaches assurance' : null,
    assurance.value && destructive.value ? 'may delete assurance content' : null].filter(Boolean).join(', ')
  return `${may.charAt(0).toUpperCase()}${may.slice(1)} in ${where}, for ${lifetimeDays.value} days.`
})
const errorOn = (field: string): string | null => (failure.value?.field === field ? failure.value.message : null)

const make = async (): Promise<void> => {
  busy.value = true
  failure.value = null
  try {
    emit('made', await createToken({
      name: name.value, engagements: places.value, spaces: within.value, write: write.value,
      assurance: assurance.value,
      destructive: assurance.value && destructive.value, lifetime_days: lifetimeDays.value,
    }))
  } catch (error) {
    failure.value = error instanceof AccessRefused
      ? { field: error.field, message: error.message }
      : { field: null, message: 'The server could not be reached.' }
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <form
    class="card form token-form"
    data-testid="token-form"
    @submit.prevent="make"
  >
    <h2 class="section-title token-form__title">
      New token
    </h2>
    <label class="field">
      <span>Name</span>
      <input
        v-model="name"
        name="name"
        required
        maxlength="120"
        placeholder="what it is for, e.g. laptop agent"
        :aria-invalid="errorOn('name') !== null"
      >
      <span
        v-if="errorOn('name')"
        class="field-error"
        role="alert"
      >{{ errorOn('name') }}</span>
    </label>
    <fieldset
      v-if="engagements.length > 1"
      class="field token-form__places"
    >
      <legend>Reaches</legend>
      <label
        v-for="engagement in engagements"
        :key="engagement"
        class="check"
      >
        <input
          v-model="places"
          type="checkbox"
          :value="engagement"
        >
        {{ engagement }}
      </label>
    </fieldset>
    <fieldset
      v-if="offered.length > 0"
      class="field token-form__places"
      data-testid="token-spaces"
    >
      <legend>Only these spaces</legend>
      <label
        v-for="space in offered"
        :key="space"
        class="check"
      >
        <input
          v-model="within"
          type="checkbox"
          name="spaces"
          :value="space"
        >
        {{ space }}
      </label>
      <span class="field-hint">
        With none chosen it reaches every space you do. With some, it reaches those and the enterprise
        baseline, and nothing of the engagement outside them.
      </span>
    </fieldset>
    <label class="check">
      <input
        v-model="write"
        type="checkbox"
        name="write"
      >
      May write (without this it only reads)
    </label>
    <label class="check">
      <input
        v-model="assurance"
        type="checkbox"
        name="assurance"
      >
      Reaches the assurance store
    </label>
    <label
      v-if="assurance"
      class="check"
    >
      <input
        v-model="destructive"
        type="checkbox"
        name="destructive"
      >
      May delete assurance content, which cannot be restored
    </label>
    <label class="field">
      <span>Lives for (days)</span>
      <input
        v-model.number="lifetimeDays"
        name="lifetime_days"
        type="number"
        min="1"
        required
        :aria-invalid="errorOn('lifetime_days') !== null"
      >
      <span
        v-if="errorOn('lifetime_days')"
        class="field-error"
        role="alert"
        data-testid="lifetime-refused"
      >{{ errorOn('lifetime_days') }}</span>
    </label>
    <p
      class="field-hint"
      data-testid="token-summary"
    >
      {{ summary }} It cannot administer.
    </p>
    <p
      v-if="failure && failure.field !== 'name' && failure.field !== 'lifetime_days'"
      class="field-error"
      role="alert"
    >
      {{ failure.message }}
    </p>
    <div class="actions">
      <button
        type="submit"
        class="btn btn--primary"
        :disabled="busy"
      >
        Make token
      </button>
      <button
        type="button"
        class="btn"
        @click="emit('cancel')"
      >
        Cancel
      </button>
    </div>
  </form>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.token-form { max-width: 520px; }
.token-form__title { margin-top: 0; }
.token-form__places { border: 0; padding: 0; margin: 0; }
.token-form__places legend { padding: 0; margin-bottom: 4px; }
</style>
