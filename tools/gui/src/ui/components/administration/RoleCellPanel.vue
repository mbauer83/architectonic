<script setup lang="ts">
/**
 * One cell of the role matrix opened: every role its subject holds at that place, each with its end and
 * *Remove*, and *+ Add role here*. A removal applies at once and offers *Undo*; removing one's own Admin
 * role asks first and names who still administers the place.
 */
import { computed, inject, ref } from 'vue'
import { refusalMessage } from '../../../adapters/http/accessClient'
import { makeChanges } from '../../../adapters/http/adminAccessClient'
import type { Assignment } from '../../../domain/schemas/accessAdministration'
import { breadthWords, type MatrixRole } from '../../../domain/roleMatrix'
import type { NameOf } from '../../../domain/identityChangeRecords'
import { ADMIN_ROLE, roleName } from '../../../domain/accessRoles'
import { removalOf, restorationOf } from '../../../domain/rolePlaces'
import { shownDay } from '../../../domain/posixTime'
import { toastKey } from '../../keys'
import ConfirmDialog from '../ConfirmDialog.vue'
import DeactivatedMarker from './DeactivatedMarker.vue'

const props = defineProps<{
  title: string
  roles: readonly MatrixRole[]
  canAdd: boolean
  here: string
  me: string | null
  /** Who else administers this place, by name: what removing one's own Admin role leaves. */
  otherAdministrators: readonly string[]
  nameOf: NameOf
}>()
const emit = defineEmits<{ changed: [], add: [], close: [] }>()
const toast = inject(toastKey, () => undefined)

const failure = ref<string | null>(null)
const ownAdmin = ref<Assignment | null>(null)
const leftWith = computed(() => props.otherAdministrators.join(', ') || 'only system administrators')

const remove = async (assignment: Assignment): Promise<void> => {
  const removal = removalOf(assignment, props.here)
  if (removal === null) return
  failure.value = null
  try {
    await makeChanges([removal])
    toast(`Removed ${roleName(assignment.role)} from ${props.nameOf(assignment.subject_id)}.`, 'info', 8000, {
      label: 'Undo',
      run: () => { void makeChanges([restorationOf(removal, assignment.expires_at)]).then(() => emit('changed')) },
    })
    emit('changed')
  } catch (error) {
    failure.value = refusalMessage(error)
  }
}

const ask = (assignment: Assignment): void => {
  const mine = assignment.subject_kind === 'account' && assignment.subject_id === props.me
    && assignment.role === ADMIN_ROLE
  if (mine) ownAdmin.value = assignment
  else void remove(assignment)
}
const confirmOwn = (): void => {
  const assignment = ownAdmin.value
  ownAdmin.value = null
  if (assignment !== null) void remove(assignment)
}
</script>

<template>
  <aside
    class="card cell-panel"
    data-testid="role-cell"
  >
    <header class="cell-panel__head">
      <strong>{{ title }}</strong>
      <button
        type="button"
        class="btn btn--small"
        aria-label="Close"
        @click="emit('close')"
      >
        ×
      </button>
    </header>
    <p
      v-for="role in roles"
      :key="role.assignment.id"
      class="cell-panel__role"
    >
      <span>
        <strong>{{ roleName(role.assignment.role) }}</strong>
        <DeactivatedMarker
          v-if="role.assignment.deactivated"
          :deactivated="role.assignment.deactivated"
        />
        <span class="muted"> · {{ role.assignment.expires_at === null
          ? 'no end' : `until ${shownDay(role.assignment.expires_at)}` }}
          {{ role.breadth === 'here' ? '' : ` · ${breadthWords(role.breadth)}` }}</span>
      </span>
      <button
        v-if="!role.assignment.deactivated && removalOf(role.assignment, here)"
        type="button"
        class="btn btn--small"
        @click="ask(role.assignment)"
      >
        Remove
      </button>
    </p>
    <p
      v-if="failure"
      class="field-error"
      role="alert"
    >
      {{ failure }}
    </p>
    <button
      v-if="canAdd"
      type="button"
      class="btn btn--small cell-panel__add"
      @click="emit('add')"
    >
      + Add role here
    </button>
    <ConfirmDialog
      v-if="ownAdmin"
      title="Remove your own Admin role?"
      confirm-label="Remove my Admin role"
      destructive
      @cancel="ownAdmin = null"
      @confirm="confirmOwn"
    >
      <p>You stop administering {{ here }}. It is still administered by {{ leftWith }}.</p>
    </ConfirmDialog>
  </aside>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.cell-panel { display: flex; flex-direction: column; gap: 8px; font-size: 13px; }
.cell-panel__head { display: flex; justify-content: space-between; align-items: center; }
.cell-panel__role { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin: 0; }
.cell-panel__add { align-self: flex-start; }
</style>
