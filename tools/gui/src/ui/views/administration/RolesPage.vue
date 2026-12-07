<script setup lang="ts">
/**
 * Roles in this engagement as a matrix: accounts and groups by the engagement as a whole and each of its
 * spaces, every role a subject holds in its cell. A role given wider than the cell — on the whole
 * deployment, or on a space for every engagement — is marked so. Every row ends in *+ Add*; a cell opens
 * to its roles. System administrators reach everything and are named above, not listed.
 */
import { computed, onMounted, ref } from 'vue'
import { explainAccess, refusalMessage } from '../../../adapters/http/accessClient'
import { listAssignments, listRoles } from '../../../adapters/http/adminAccessClient'
import type { Administrator } from '../../../domain/schemas/access'
import type { Assignment, Role } from '../../../domain/schemas/accessAdministration'
import { engagementOf, roleName } from '../../../domain/accessRoles'
import { rolePlaces } from '../../../domain/rolePlaces'
import { assignmentMatrix, breadthWords, type MatrixColumn, type MatrixRow } from '../../../domain/roleMatrix'
import { ATTENTION_DAYS } from '../../../domain/administrationAttention'
import { nowInSeconds } from '../../../domain/posixTime'
import { useAccess } from '../../composables/useAccess'
import { useAdministrationNames } from '../../composables/useAdministrationNames'
import RoleCellPanel from '../../components/administration/RoleCellPanel.vue'
import GiveRolesDialog from '../../components/administration/GiveRolesDialog.vue'
import SubjectPicker from '../../components/administration/SubjectPicker.vue'
import DeactivatedMarker from '../../components/administration/DeactivatedMarker.vue'

const { state } = useAccess()
const names = useAdministrationNames()
const assignments = ref<readonly Assignment[]>([])
const roles = ref<readonly Role[]>([])
const administrators = ref<readonly Administrator[]>([])
const failure = ref<string | null>(null)
const text = ref('')
const role = ref('')
const place = ref('')
const ending = ref(false)
const opened = ref<{ row: MatrixRow, column: MatrixColumn } | null>(null)
type Giving = { subject: { kind: 'account' | 'group', id: string }, startAt?: string } | 'choosing' | null
const giving = ref<Giving>(null)

const here = computed(() => (state.value === null ? '' : engagementOf(state.value) ?? ''))
const places = computed(() => rolePlaces(state.value))
const spaces = computed(() => places.value
  .filter((candidate) => candidate.space !== null).map((candidate) => candidate.space ?? ''))
const matrix = computed(() => assignmentMatrix(assignments.value, spaces.value, here.value, {
  text: text.value.trim() || undefined, role: role.value || undefined,
  column: place.value || undefined,
  endingWithin: ending.value ? { now: nowInSeconds(), days: ATTENTION_DAYS } : undefined,
}, names.nameOf))
const systemAdministrators = computed(() => {
  const named = administrators.value.filter((who) => who.system_administrator)
    .map((who) => who.display_name ?? who.login)
  if (named.length === 0) return ''
  return named.length === 1
    ? `System administrator ${named[0]} reaches everything.`
    : `System administrators ${named.join(', ')} reach everything.`
})
const otherAdministrators = computed(() => administrators.value
  .filter((who) => !who.system_administrator && who.id !== state.value?.principal?.id)
  .map((who) => who.display_name ?? who.login))
const columnName = (column: MatrixColumn): string => {
  const engagement = column.detachedEngagement ?? here.value
  if (column.space === null) return `All of ${engagement}`
  return column.detachedEngagement ? `${column.space} in ${engagement}` : column.space
}
const placeKey = (column: MatrixColumn): string => (column.space === null ? 'engagement' : `space:${column.space}`)
const subjectLine = (row: MatrixRow): string => {
  if (row.subjectKind === 'account') return ''
  const group = names.groups.value.find((candidate) => candidate.id === row.subjectId)
  if (group === undefined) return 'group'
  return `group of ${group.scope === 'deployment' ? 'the deployment' : group.engagement} · ${group.members.length}`
}

const load = async (): Promise<void> => {
  try {
    assignments.value = await listAssignments()
  } catch (error) {
    failure.value = refusalMessage(error)
  }
}
const changed = async (): Promise<void> => {
  giving.value = null
  await load()
}
const addHere = (): void => {
  const cell = opened.value
  if (cell === null) return
  giving.value = { subject: { kind: cell.row.subjectKind, id: cell.row.subjectId }, startAt: placeKey(cell.column) }
}

onMounted(async () => {
  const [, everyRole, explained] = await Promise.all([
    names.load(), listRoles().catch(() => []), explainAccess({}).catch(() => null), load(),
  ])
  roles.value = everyRole
  administrators.value = explained?.administered_by ?? []
})
</script>

<template>
  <div class="roles">
    <div class="actions roles__head">
      <h1 class="page-title">
        Roles in {{ here }}
      </h1>
      <button
        type="button"
        class="btn btn--primary"
        @click="giving = 'choosing'"
      >
        Give roles
      </button>
    </div>
    <div class="actions roles__filters">
      <input
        v-model="text"
        class="input"
        type="search"
        placeholder="Person or group"
        aria-label="Person or group"
      >
      <select
        v-model="role"
        class="input"
        aria-label="Role"
      >
        <option value="">
          Any role
        </option>
        <option
          v-for="candidate in roles"
          :key="candidate.id"
          :value="candidate.id"
        >
          {{ roleName(candidate.name) }}
        </option>
      </select>
      <select
        v-model="place"
        class="input"
        aria-label="Place"
      >
        <option value="">
          Every place
        </option>
        <option
          v-for="column in matrix.columns"
          :key="column.key"
          :value="column.key"
        >
          {{ columnName(column) }}
        </option>
      </select>
      <label class="check"><input
        v-model="ending"
        type="checkbox"
      > Ending within {{ ATTENTION_DAYS }} days</label>
    </div>
    <p
      v-if="systemAdministrators"
      class="page-lead"
    >
      {{ systemAdministrators }}
    </p>
    <p
      v-if="failure"
      class="notice notice--danger"
      role="alert"
    >
      {{ failure }}
    </p>
    <div
      class="roles__body"
      :class="{ 'roles__body--with-panel': opened }"
      data-testid="roles-body"
    >
      <div class="card roles__table">
        <table
          class="matrix"
          data-testid="role-matrix"
        >
          <thead>
            <tr>
              <th>Who</th>
              <th
                v-for="column in matrix.columns"
                :key="column.key"
              >
                {{ columnName(column) }}
              </th>
              <th />
            </tr>
          </thead>
          <tbody>
            <tr v-if="matrix.rows.length === 0">
              <td :colspan="matrix.columns.length + 2">
                No role assignments match.
              </td>
            </tr>
            <tr
              v-for="row in matrix.rows"
              :key="row.key"
            >
              <th scope="row">
                {{ names.nameOf(row.subjectId) }}
                <span class="matrix__sub">{{ subjectLine(row) }}</span>
              </th>
              <td
                v-for="column in matrix.columns"
                :key="column.key"
              >
                <button
                  type="button"
                  class="matrix__cell"
                  :class="{ 'matrix__cell--open': opened?.row.key === row.key && opened?.column.key === column.key }"
                  :aria-label="column.detachedEngagement ? undefined
                    : `${names.nameOf(row.subjectId)} in ${columnName(column)}`"
                  :disabled="!!column.detachedEngagement && matrix.cell(row, column).length === 0"
                  @click="opened = { row, column }"
                >
                  <span
                    v-for="{ assignment, breadth } in matrix.cell(row, column)"
                    :key="assignment.id"
                    class="chip"
                    :class="{ 'chip--quiet': breadth !== 'here' || assignment.deactivated }"
                  >{{ roleName(assignment.role) }}<template
                    v-if="breadth !== 'here'"
                  > · {{ breadthWords(breadth) }}</template>
                    <DeactivatedMarker
                      v-if="assignment.deactivated"
                      :deactivated="assignment.deactivated"
                    />
                  </span>
                  <span
                    v-if="!column.detachedEngagement && matrix.cell(row, column).length === 0"
                    class="matrix__empty"
                  >+</span>
                </button>
              </td>
              <td>
                <button
                  type="button"
                  class="btn btn--small"
                  @click="giving = { subject: { kind: row.subjectKind, id: row.subjectId } }"
                >
                  + Add
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <RoleCellPanel
        v-if="opened"
        :key="`${opened.row.key}|${opened.column.key}`"
        :title="`${names.nameOf(opened.row.subjectId)} · ${columnName(opened.column)}`"
        :roles="matrix.cell(opened.row, opened.column)"
        :can-add="!opened.column.detachedEngagement"
        :here="here"
        :me="state?.principal?.id ?? null"
        :other-administrators="otherAdministrators"
        :name-of="names.nameOf"
        @changed="load"
        @add="addHere"
        @close="opened = null"
      />
    </div>
    <SubjectPicker
      v-if="giving === 'choosing'"
      :here="here"
      @cancel="giving = null"
      @chosen="(subject) => { giving = { subject } }"
    />
    <GiveRolesDialog
      v-else-if="giving"
      :subjects="[giving.subject]"
      :roles="roles"
      :places="places"
      :name-of="names.nameOf"
      :start-at="giving.startAt"
      @cancel="giving = null"
      @done="changed"
    />
  </div>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.roles__head { justify-content: space-between; }
.roles__filters { margin: 8px 0 12px; }
.roles__body { display: grid; grid-template-columns: minmax(0, 1fr); gap: 16px; align-items: start; }
/* The panel's column is there only while a cell is open: reserved, it pushed the last columns behind a scroll. */
.roles__body--with-panel { grid-template-columns: minmax(0, 1fr) minmax(260px, 320px); }
.roles__table { padding: 0; overflow-x: auto; }
.matrix { width: 100%; border-collapse: collapse; font-size: 13px; }
.matrix th, .matrix td {
  padding: 8px 12px; text-align: left; border-bottom: 1px solid var(--hair); vertical-align: top;
}
.matrix thead th {
  font-size: 11px; font-weight: 600; text-transform: uppercase; letter-spacing: .05em; color: var(--muted);
  background: var(--hover); white-space: nowrap;
}
.matrix tbody th { font-weight: 500; }
.matrix__sub { display: block; font-size: 12px; font-weight: 400; color: var(--muted); }
.matrix__cell {
  display: flex; flex-wrap: wrap; gap: 4px; min-height: 26px; min-width: 60px; width: 100%; padding: 2px;
  border: 2px solid transparent; border-radius: 5px; background: none; cursor: pointer; font: inherit; text-align: left;
}
.matrix__cell:hover:not(:disabled) { background: var(--hover); }
.matrix__cell:disabled { cursor: default; }
.matrix__cell .chip :deep(.chip) { padding: 0 4px; border: 0; }
.matrix__cell--open { border-color: var(--accent); }
.matrix__empty { color: var(--faint); }
@media (max-width: 1100px) { .roles__body--with-panel { grid-template-columns: 1fr; } }
</style>
