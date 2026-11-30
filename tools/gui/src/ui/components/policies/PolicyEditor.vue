<script setup lang="ts">
/**
 * Editing the deployment's policy text. The only act on the text is *Preview changes*: the server checks
 * it and says either what is wrong with it — each problem on its own line — or who gains and loses what,
 * with the totals and the preview's digest. Only then is *Activate…* offered, naming the counts; it
 * activates exactly what was previewed, and if anything moved since, the server refuses (409), the text
 * stays, and *Preview again* is offered.
 */
import { computed, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { AccessRefused } from '../../../adapters/http/accessClient'
import { activatePolicySet, previewPolicySet } from '../../../adapters/http/policyClient'
import type { PolicyPreview } from '../../../domain/schemas/accessAdministration'
import type { NameOf } from '../../../domain/identityChangeRecords'
import { ADMINISTRATION_ADDRESSES } from '../../router/accountAddresses'
import ConfirmDialog from '../ConfirmDialog.vue'
import ChangePreview from '../administration/ChangePreview.vue'

const props = defineProps<{ nameOf: NameOf }>()
const text = defineModel<string>({ required: true })
const emit = defineEmits<{ activated: [], cancel: [] }>()

const preview = ref<PolicyPreview | null>(null)
const failure = ref<string | null>(null)
const stale = ref(false)
const confirming = ref(false)
const activated = ref(false)
const busy = ref(false)

// A preview is of the text as it was: typing makes it stale, so activating needs a new one.
watch(text, () => { preview.value = null })
const activatable = computed(() => preview.value !== null && preview.value.problems.length === 0)
const said = (error: unknown): string => (error instanceof AccessRefused ? error.message : 'The server could not be reached.')

const askPreview = async (): Promise<void> => {
  busy.value = true
  failure.value = null
  stale.value = false
  try {
    preview.value = await previewPolicySet(text.value)
  } catch (error) {
    failure.value = said(error)
  } finally {
    busy.value = false
  }
}

const activate = async (): Promise<void> => {
  const previewed = preview.value
  confirming.value = false
  if (previewed === null) return
  try {
    await activatePolicySet(text.value, previewed.digest)
    activated.value = true
    emit('activated')
  } catch (error) {
    preview.value = null
    if (error instanceof AccessRefused && error.status === 409) stale.value = true
    else failure.value = said(error)
  }
}
</script>

<template>
  <section
    class="editor"
    data-testid="policy-editor"
  >
    <textarea
      v-model="text"
      class="input editor__text"
      spellcheck="false"
      aria-label="Policy text"
      rows="22"
    />
    <div class="actions">
      <button
        type="button"
        class="btn btn--primary"
        :disabled="busy"
        @click="askPreview"
      >
        {{ stale ? 'Preview again' : 'Preview changes' }}
      </button>
      <button
        v-if="activatable"
        type="button"
        class="btn btn--danger"
        @click="confirming = true"
      >
        Activate…
      </button>
      <button
        type="button"
        class="btn"
        @click="emit('cancel')"
      >
        Cancel
      </button>
    </div>
    <p
      v-if="stale"
      class="notice notice--warn"
      role="alert"
      data-testid="policy-stale"
    >
      What these policies change moved since your preview. Your text is kept; preview again.
    </p>
    <p
      v-if="failure"
      class="notice notice--danger"
      role="alert"
    >
      {{ failure }}
    </p>
    <p
      v-if="activated"
      class="notice"
      data-testid="policy-activated"
    >
      Activated. <RouterLink :to="ADMINISTRATION_ADDRESSES.log">
        See it in the decision log
      </RouterLink>
    </p>
    <div
      v-if="preview"
      class="card editor__preview"
      data-testid="policy-preview"
    >
      <template v-if="preview.problems.length > 0">
        <h3>{{ preview.problems.length }} {{ preview.problems.length === 1 ? 'problem' : 'problems' }}; nothing can be activated</h3>
        <ul class="editor__problems">
          <li
            v-for="problem in preview.problems"
            :key="problem"
          >
            {{ problem }}
          </li>
        </ul>
      </template>
      <template v-else>
        <ChangePreview
          :preview="preview"
          :name-of="props.nameOf"
        />
        <p class="muted">
          Digest <code>{{ preview.digest.slice(0, 12) }}</code>
        </p>
      </template>
    </div>
    <ConfirmDialog
      v-if="confirming && preview"
      title="Activate these policies?"
      :confirm-label="`Activate: ${preview.gained_total} gained, ${preview.lost_total} lost`"
      destructive
      @cancel="confirming = false"
      @confirm="activate"
    >
      <p>
        They hold from the next request. {{ preview.gained_total }} cells are gained and {{ preview.lost_total }}
        lost, as previewed (digest <code>{{ preview.digest.slice(0, 12) }}</code>).
      </p>
    </ConfirmDialog>
  </section>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.editor { display: flex; flex-direction: column; gap: 10px; }
.editor__text { width: 100%; font-family: monospace; font-size: 12px; line-height: 1.5; }
.editor__preview h3 { font-size: 13px; margin: 0 0 6px; color: var(--danger-strong); }
.editor__problems { margin: 0; padding-left: 18px; font-size: 13px; }
</style>
