<script setup lang="ts">
/**
 * Changes: every administrative change in the places the caller administers, newest first, each as a
 * sentence — the changes one act made in one batch as one row with its count, which opens to them. A row
 * whose changes the batch can take back offers *Revert…* — a disable offers *Enable* — which previews the
 * inverse and makes it as a new batch of its own.
 */
import { computed, inject, onMounted, ref } from 'vue'
import { listChanges, type IdentityChange } from '../../../adapters/http/adminAccessClient'
import { AccessRefused } from '../../../adapters/http/accessClient'
import type { IdentityChangeRecord } from '../../../domain/schemas/accessAdministration'
import {
  batchSentence, changeRows, changeSentence, inverseLabel, inversesOf, type ChangeRow,
} from '../../../domain/identityChangeRecords'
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
const reverting = ref<{ row: ChangeRow, inverse: IdentityChange[] } | null>(null)
const opened = ref<string | null>(null)

const here = computed(() => (state.value === null ? null : engagementOf(state.value)))
const kinds = computed(() => new Map([['kind', [...new Set((changes.value ?? []).map((change) => change.kind))].sort()]]))
const shown = computed(() => changeRows((changes.value ?? [])
  .filter((change) => !filters.value.kind || change.kind === filters.value.kind)))
/** A row in words: the change itself, or the batch and its count. */
const sentence = (row: ChangeRow): string =>
  (row.records.length === 1 && row.records[0] !== undefined ? changeSentence(row.records[0], nameOf) : batchSentence(row, nameOf))
/** How taking a row back is offered: *Enable* for a lone disable, *Revert…* otherwise. */
const label = (row: ChangeRow): string =>
  (row.records.length === 1 && row.records[0] !== undefined ? inverseLabel(row.records[0]) : 'Revert…')

const load = async (): Promise<void> => {
  try {
    changes.value = await listChanges()
  } catch (error) {
    failure.value = error instanceof AccessRefused ? error.message : 'The server could not be reached.'
  }
}

const revert = (row: ChangeRow): void => {
  const inverse = inversesOf(row, here.value)
  if (inverse.length > 0) reverting.value = { row, inverse }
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
          v-for="row in shown"
          :key="row.key"
          class="changes__row"
        >
          <div class="changes__line">
            <button
              v-if="row.records.length > 1"
              type="button"
              class="btn btn--link changes__batch"
              :aria-expanded="opened === row.key"
              @click="opened = opened === row.key ? null : row.key"
            >
              {{ sentence(row) }}
            </button>
            <span v-else>{{ sentence(row) }}</span>
            <span class="muted"> · {{ shownWhen(row.records[0]?.at ?? 0) }}</span>
            <button
              v-if="inversesOf(row, here).length > 0"
              type="button"
              class="btn btn--small changes__revert"
              @click="revert(row)"
            >
              {{ label(row) }}
            </button>
          </div>
          <ul
            v-if="opened === row.key"
            class="changes__members"
          >
            <li
              v-for="record in row.records"
              :key="record.id"
            >
              {{ changeSentence(record, nameOf) }}
            </li>
          </ul>
        </li>
      </ul>
    </div>
    <PreviewedChangeDialog
      v-if="reverting"
      :title="`${label(reverting.row).replace('…', '')}: ${sentence(reverting.row)}`"
      :confirm-label="label(reverting.row).replace('…', '')"
      :changes="reverting.inverse"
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
.changes__list > li { padding: 10px 16px; font-size: 13px; border-bottom: 1px solid var(--hair); }
.changes__list > li:last-child { border-bottom: 0; }
.changes__line { display: flex; align-items: center; gap: 6px; }
.changes__batch { font-size: 13px; }
.changes__revert { margin-left: auto; }
.changes__members { margin: 6px 0 0; padding-left: 18px; color: var(--text-2); }
</style>
