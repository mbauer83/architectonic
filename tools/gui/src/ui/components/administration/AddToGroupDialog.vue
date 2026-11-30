<script setup lang="ts">
/**
 * Add one or several accounts to a group, until a day or for good: the group is chosen first, then the
 * preview shows what its members would gain, and only then the memberships are made, as one batch.
 */
import { computed, ref } from 'vue'
import type { Group } from '../../../domain/schemas/accessAdministration'
import type { NameOf } from '../../../domain/identityChangeRecords'
import type { IdentityChange } from '../../../adapters/http/adminAccessClient'
import { dayToSeconds } from '../../../domain/posixTime'
import ConfirmDialog from '../ConfirmDialog.vue'
import PreviewedChangeDialog from './PreviewedChangeDialog.vue'

const props = defineProps<{ accountIds: readonly string[], groups: readonly Group[], nameOf: NameOf }>()
const emit = defineEmits<{ done: [made: number], cancel: [] }>()

const groupId = ref(props.groups[0]?.id ?? '')
const until = ref('')
const previewing = ref(false)
const who = computed(() => (props.accountIds.length === 1
  ? props.nameOf(props.accountIds[0] ?? '')
  : `${props.accountIds.length} accounts`))
const changes = computed<IdentityChange[]>(() => props.accountIds.map((accountId) => ({
  kind: 'add_member', group_id: groupId.value, account_id: accountId,
  expires_at: until.value === '' ? null : dayToSeconds(until.value),
})))
const place = (group: Group): string => (group.scope === 'deployment' ? 'the deployment' : group.engagement ?? '')
</script>

<template>
  <ConfirmDialog
    v-if="!previewing"
    :title="`Add ${who} to a group`"
    confirm-label="Preview"
    :blocked="groupId === ''"
    @cancel="emit('cancel')"
    @confirm="previewing = true"
  >
    <p v-if="groups.length === 0">
      There is no group yet.
    </p>
    <label
      v-else
      class="field"
    >
      <span>Group</span>
      <select v-model="groupId">
        <option
          v-for="group in groups"
          :key="group.id"
          :value="group.id"
        >
          {{ group.name }} — of {{ place(group) }}
        </option>
      </select>
    </label>
    <label class="field">
      <span>Until (optional)</span>
      <input
        v-model="until"
        type="date"
      >
    </label>
  </ConfirmDialog>
  <PreviewedChangeDialog
    v-else
    :title="`Add ${who} to ${nameOf(groupId)}`"
    confirm-label="Add"
    :changes="changes"
    :name-of="nameOf"
    @cancel="previewing = false"
    @done="emit('done', $event)"
  />
</template>

<style scoped src="../../styles/accessPages.css"></style>
