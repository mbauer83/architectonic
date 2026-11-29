<script setup lang="ts">
/**
 * Give one or several accounts or groups several roles in one act: rows of role · place · until, then the preview of
 * what changes for whom — group members included — and only then the change, as one batch.
 */
import { computed, ref } from 'vue'
import type { Role } from '../../../domain/schemas/accessAdministration'
import type { NameOf } from '../../../domain/identityChangeRecords'
import { assignmentOf, emptyRoleRow, type RolePlace, type RoleRow } from '../../../domain/rolePlaces'
import type { IdentityChange } from '../../../adapters/http/adminAccessClient'
import ConfirmDialog from '../ConfirmDialog.vue'
import PreviewedChangeDialog from './PreviewedChangeDialog.vue'
import RoleRowsEditor from './RoleRowsEditor.vue'

const props = defineProps<{
  subjects: readonly { readonly kind: 'account' | 'group', readonly id: string }[]
  roles: readonly Role[]
  places: readonly RolePlace[]
  nameOf: NameOf
  /** The place the first row starts on, as a cell's *+ Add role here* offers it. */
  startAt?: string
}>()
const emit = defineEmits<{ done: [made: number], cancel: [] }>()

const rows = ref<RoleRow[]>([{ ...emptyRoleRow(props.places), place: props.startAt ?? emptyRoleRow(props.places).place }])
const previewing = ref(false)
const changes = computed<IdentityChange[]>(() => props.subjects.flatMap((subject) => rows.value
  .map((row) => assignmentOf(subject, row, props.places))
  .filter((change): change is NonNullable<typeof change> => change !== null)))
const who = computed(() => (props.subjects.length === 1
  ? props.nameOf(props.subjects[0]?.id ?? '')
  : `${props.subjects.length} accounts`))
</script>

<template>
  <ConfirmDialog
    v-if="!previewing"
    :title="`Give ${who} roles`"
    confirm-label="Preview"
    :blocked="changes.length === 0"
    @cancel="emit('cancel')"
    @confirm="previewing = true"
  >
    <RoleRowsEditor
      v-model="rows"
      :roles="roles"
      :places="places"
    />
  </ConfirmDialog>
  <PreviewedChangeDialog
    v-else
    :title="`Give ${who} ${changes.length} ${changes.length === 1 ? 'role' : 'roles'}`"
    confirm-label="Give roles"
    :changes="changes"
    :name-of="nameOf"
    @cancel="previewing = false"
    @done="emit('done', $event)"
  />
</template>
