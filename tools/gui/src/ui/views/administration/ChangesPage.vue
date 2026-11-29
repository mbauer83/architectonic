<script setup lang="ts">
/**
 * Changes: every administrative change in the places the caller administers, newest first, each as a
 * sentence. A change whose inverse the batch can make offers *Revert…* — a disable offers *Enable* — which
 * previews the inverse and makes it as a new change of its own.
 */
import { computed, inject, onMounted, ref } from 'vue'
import { listChanges, type IdentityChange } from '../../../adapters/http/adminAccessClient'
import { AccessRefused } from '../../../adapters/http/accessClient'
import type { IdentityChangeRecord } from '../../../domain/schemas/accessAdministration'
import { changeSentence, inverseLabel, inverseOf } from '../../../domain/identityChangeRecords'
import { engagementOf } from '../../../domain/accessRoles'
import { shownWhen } from '../../../domain/posixTime'
import { useAccess } from '../../composables/useAccess'
import { useAdministrationNames } from '../../composables/useAdministrationNames'
import { toastKey } from '../../keys'
import FilterBar from '../../components/FilterBar.vue'
import PreviewedChangeDialog from '../../components/administration/PreviewedChangeDialog.vue'

const { state } = useAccess()
const toast = inject(toastKey, () => undefined)
const { load: loadNames, nameOf } = useAdministrationNames()
const changes = ref<readonly IdentityChangeRecord[] | null>(null)
const failure = ref<string | null>(null)
const filters = ref<Record<string, string>>({ kind: '' })
const reverting = ref<{ record: IdentityChangeRecord, inverse: IdentityChange } | null>(null)

const here = computed(() => (state.value === null ? null : engagementOf(state.value)))
const kinds = computed(() => new Map([['kind', [...new Set((changes.value ?? []).map((change) => change.kind))].sort()]]))
const shown = computed(() => (changes.value ?? []).filter((change) => !filters.value.kind || change.kind === filters.value.kind))

const load = async (): Promise<void> => {
  try {
    changes.value = await listChanges()
  } catch (error) {
    failure.value = error instanceof AccessRefused ? error.message : 'The server could not be reached.'
  }
}

const revert = (record: IdentityChangeRecord): void => {
  const inverse = inverseOf(record, here.value)
  if (inverse !== null) reverting.value = { record, inverse }
}
const reverted = async (): Promise<void> => {
  reverting.value = null
  toast('Reverted. The change back is listed first.')
  await load()
}

onMounted(async () => {
  await loadNames()
  await load()
})
</script>

<template>
  <div class="changes">
    <h1 class="page-title">
      Changes
    </h1>
    <p class="page-lead">
      Every change to who may do what, newest first.
    </p>
    <p
      v-if="failure"
      class="notice notice--danger"
      role="alert"
    >
      {{ failure }}
    </p>
    <div class="card changes__card">
      <FilterBar
        v-model="filters"
        :filters="[{ field: 'kind', allLabel: 'Every kind of change' }]"
        :options-for="kinds"
      />
      <ul
        class="changes__list"
        data-testid="changes"
      >
        <li v-if="changes !== null && shown.length === 0">
          Nothing yet.
        </li>
        <li
          v-for="record in shown"
          :key="record.id"
        >
          <span>
            {{ changeSentence(record, nameOf) }}
            <span class="muted"> · {{ shownWhen(record.at) }}</span>
          </span>
          <button
            v-if="inverseOf(record, here)"
            type="button"
            class="btn btn--small"
            @click="revert(record)"
          >
            {{ inverseLabel(record) }}
          </button>
        </li>
      </ul>
    </div>
    <PreviewedChangeDialog
      v-if="reverting"
      :title="`${inverseLabel(reverting.record).replace('…', '')}: ${changeSentence(reverting.record, nameOf)}`"
      :confirm-label="inverseLabel(reverting.record).replace('…', '')"
      :changes="[reverting.inverse]"
      :name-of="nameOf"
      @cancel="reverting = null"
      @done="reverted"
    />
  </div>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.changes { max-width: 980px; }
.changes__card { padding: 0; overflow: hidden; }
.changes__list { list-style: none; margin: 0; padding: 0; }
.changes__list li {
  display: flex; justify-content: space-between; align-items: center; gap: 16px; padding: 10px 16px;
  font-size: 13px; border-bottom: 1px solid var(--hair);
}
.changes__list li:last-child { border-bottom: 0; }
</style>
