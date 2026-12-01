<script setup lang="ts">
/**
 * Groups: each with the one place it belongs to and its member count; a group opens beside the list. A
 * new group asks which place it belongs to — the deployment for a system administrator, or this
 * engagement.
 */
import { computed, onMounted, ref } from 'vue'
import { refusalMessage } from '../../../adapters/http/accessClient'
import { createGroup } from '../../../adapters/http/adminAccessClient'
import type { Group } from '../../../domain/schemas/accessAdministration'
import { administrationScope, engagementOf } from '../../../domain/accessRoles'
import { useAccess } from '../../composables/useAccess'
import { useAdministrationNames } from '../../composables/useAdministrationNames'
import DataTable from '../../components/DataTable.vue'
import ConfirmDialog from '../../components/ConfirmDialog.vue'
import GroupDetail from '../../components/administration/GroupDetail.vue'
import DeactivatedMarker from '../../components/administration/DeactivatedMarker.vue'

const { state } = useAccess()
const names = useAdministrationNames()
const scope = computed(() => administrationScope(state.value))
const here = computed(() => (state.value === null ? null : engagementOf(state.value)))
const openId = ref<string | null>(null)
const making = ref(false)
const newName = ref('')
const newPlace = ref<Group['scope']>('engagement')
const failure = ref<string | null>(null)
const COLUMNS = [
  { key: 'name', label: 'Name' }, { key: 'place', label: 'Belongs to' },
  { key: 'members', label: 'Members', align: 'right' as const },
]

const opened = computed(() => names.groups.value.find((group) => group.id === openId.value) ?? null)
const placeOf = (group: Group): string => (group.scope === 'deployment' ? 'the deployment' : group.engagement ?? '')
/** Only the administrators of the place a group belongs to change its members. */
const mayChange = (group: Group): boolean =>
  scope.value?.kind === 'deployment'
  || (group.scope === 'engagement' && group.engagement === here.value && scope.value !== null)

const make = async (): Promise<void> => {
  failure.value = null
  try {
    const made = await createGroup(newName.value.trim(), newPlace.value)
    making.value = false
    newName.value = ''
    await names.load()
    openId.value = made.id
  } catch (error) {
    failure.value = refusalMessage(error)
  }
}
const deleted = async (): Promise<void> => {
  openId.value = null
  await names.load()
}

onMounted(names.load)
</script>

<template>
  <div class="groups">
    <div class="actions groups__head">
      <h1 class="page-title">
        Groups
      </h1>
      <button
        type="button"
        class="btn btn--primary"
        @click="making = true"
      >
        New group
      </button>
    </div>
    <div class="groups__body">
      <div class="card groups__table">
        <DataTable
          :columns="COLUMNS"
          :rows="names.groups.value"
          row-key="id"
          selectable
          :selected-key="openId"
          empty-message="No groups yet."
          @row-click="(id) => { openId = id }"
        >
          <template #name="{ row }">
            {{ row.name }}
            <DeactivatedMarker
              v-if="row.deactivated"
              :deactivated="row.deactivated"
            />
          </template>
          <template #place="{ row }">
            {{ placeOf(row) }}
          </template>
          <template #members="{ row }">
            {{ row.members.length }}
          </template>
        </DataTable>
      </div>
      <GroupDetail
        v-if="opened"
        :group="opened"
        :may-change="mayChange(opened)"
        :accounts="names.accounts.value"
        :name-of="names.nameOf"
        @changed="names.load"
        @deleted="deleted"
      />
    </div>
    <ConfirmDialog
      v-if="making"
      title="New group"
      confirm-label="Make group"
      :blocked="newName.trim() === ''"
      @cancel="making = false"
      @confirm="make"
    >
      <label class="field">
        <span>Name</span>
        <input v-model="newName">
      </label>
      <label class="field">
        <span>Belongs to</span>
        <select v-model="newPlace">
          <option value="engagement">{{ here }}</option>
          <option
            v-if="scope?.kind === 'deployment'"
            value="deployment"
          >The deployment</option>
        </select>
        <span class="field-hint">Only administrators of that place choose its members.</span>
      </label>
      <p
        v-if="failure"
        class="field-error"
        role="alert"
      >
        {{ failure }}
      </p>
    </ConfirmDialog>
  </div>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.groups__head { justify-content: space-between; margin-bottom: 12px; }
.groups__body {
  display: grid; grid-template-columns: minmax(0, 1fr) minmax(300px, 400px); gap: 16px; align-items: start;
}
.groups__table { padding: 0; overflow: hidden; }
@media (max-width: 1100px) { .groups__body { grid-template-columns: 1fr; } }
</style>
