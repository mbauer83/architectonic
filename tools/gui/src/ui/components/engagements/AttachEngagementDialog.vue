<script setup lang="ts">
/**
 * Adding an engagement in two steps. *Check repository* looks at it and attaches nothing: the format is
 * current, older (it would be attached read-only until its upgrade is accepted), has findings, or is
 * refused. *Attach* then attaches exactly what was checked; if the repository moved since, the server
 * refuses and the page asks for a new check.
 */
import { computed, ref, watch } from 'vue'
import { AccessRefused } from '../../../adapters/http/accessClient'
import { attachEngagement, checkEngagement, type EngagementOffer } from '../../../adapters/http/engagementsClient'
import type { EngagementCheck } from '../../../domain/schemas/engagements'
import ConfirmDialog from '../ConfirmDialog.vue'

const emit = defineEmits<{ attached: [name: string], cancel: [] }>()

const name = ref('')
const kind = ref<'git' | 'folder'>('git')
const url = ref('')
const branch = ref('main')
const folder = ref('')
const check = ref<EngagementCheck | null>(null)
const failure = ref<{ field: string | null, message: string } | null>(null)
const busy = ref(false)

const offer = computed<EngagementOffer>(() => ({
  name: name.value.trim(),
  source: kind.value === 'git'
    ? { kind: 'git', url: url.value.trim(), branch: branch.value.trim() || 'main' }
    : { kind: 'folder', path: folder.value.trim() },
}))
// What was checked is what is attached: any change to the offer asks for a new check.
watch(offer, () => { check.value = null }, { deep: true })
const ready = computed(() =>
  offer.value.name !== '' && (kind.value === 'git' ? url.value.trim() : folder.value.trim()) !== '')
const said = (error: unknown) => (error instanceof AccessRefused
  ? { field: error.field, message: error.message } : { field: null, message: 'The server could not be reached.' })
const OUTCOMES: Readonly<Record<EngagementCheck['outcome'], string>> = {
  current: 'The repository is in the current format. Ready to attach.',
  upgradable: 'The repository is in an older format. It is attached read-only until its upgrade is accepted.',
  findings: 'The repository can be attached; look at what was found first.',
  refused: 'The repository cannot be attached.',
}

const act = async (): Promise<void> => {
  busy.value = true
  failure.value = null
  try {
    if (check.value === null) {
      check.value = await checkEngagement(offer.value)
    } else {
      await attachEngagement(offer.value, check.value.digest)
      emit('attached', offer.value.name)
    }
  } catch (error) {
    if (error instanceof AccessRefused && error.status === 409 && check.value !== null) {
      check.value = null
      failure.value = { field: null, message: 'The repository changed since the check. Check it again.' }
    } else {
      failure.value = said(error)
    }
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <ConfirmDialog
    title="Add an engagement"
    :confirm-label="check === null ? 'Check repository' : 'Attach'"
    :blocked="!ready || check?.outcome === 'refused'"
    :busy="busy"
    @cancel="emit('cancel')"
    @confirm="act"
  >
    <form
      class="form"
      data-testid="attach-engagement"
      @submit.prevent="act"
    >
      <label class="field">
        <span>Name</span>
        <input
          v-model="name"
          maxlength="64"
          :aria-invalid="failure?.field === 'name'"
        >
        <span class="field-hint">Its address will be /e/{{ name.trim() || 'name' }}/.</span>
      </label>
      <div
        class="source-kind"
        role="radiogroup"
        aria-label="Source"
      >
        <label><input
          v-model="kind"
          type="radio"
          value="git"
        > A git repository</label>
        <label><input
          v-model="kind"
          type="radio"
          value="folder"
        > A folder on the server</label>
      </div>
      <template v-if="kind === 'git'">
        <label class="field">
          <span>Repository URL</span>
          <input
            v-model="url"
            placeholder="https://… or ssh://…"
          >
        </label>
        <label class="field">
          <span>Branch</span>
          <input v-model="branch">
        </label>
      </template>
      <label
        v-else
        class="field"
      >
        <span>Folder</span>
        <input
          v-model="folder"
          aria-label="Folder"
        >
        <span class="field-hint">Inside the deployment's engagements directory, named from there.</span>
      </label>
      <p
        v-if="failure"
        class="field-error"
        role="alert"
      >
        {{ failure.message }}
      </p>
      <div
        v-if="check"
        class="card outcome"
        :class="`outcome--${check.outcome}`"
        data-testid="engagement-check"
      >
        <strong>{{ OUTCOMES[check.outcome] }}</strong>
        <span class="muted">Format {{ check.format.recorded ?? 'not recorded' }};
          this product writes {{ check.format.product }}.
          {{ check.format.reason ?? '' }}</span>
        <ul
          v-if="check.format.upgrade_steps.length > 0"
          class="outcome__list"
        >
          <li
            v-for="step in check.format.upgrade_steps"
            :key="step"
          >
            Upgrade step: {{ step }}
          </li>
        </ul>
        <ul
          v-if="check.findings.length > 0"
          class="outcome__list"
        >
          <li
            v-for="finding in check.findings"
            :key="`${finding.kind}|${finding.path}`"
            :class="{ 'outcome__refuses': finding.refuses }"
          >
            <code>{{ finding.path }}</code>: {{ finding.detail }}
          </li>
        </ul>
      </div>
    </form>
  </ConfirmDialog>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.source-kind { display: flex; gap: 18px; font-size: 13px; }
.source-kind label { display: inline-flex; align-items: center; gap: 6px; }
.outcome { display: flex; flex-direction: column; gap: 6px; font-size: 13px; }
.outcome--current { border-color: var(--ok-border); }
.outcome--upgradable, .outcome--findings { border-color: var(--warn-border); }
.outcome--refused { border-color: var(--danger-border); }
.outcome__list { margin: 0; padding-left: 18px; }
.outcome__refuses { color: var(--danger-strong); }
</style>
