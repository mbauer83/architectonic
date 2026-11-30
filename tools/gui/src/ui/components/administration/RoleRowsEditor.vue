<script setup lang="ts">
/**
 * Rows of role · place · until, with *+ another role*: several roles given in one act.
 */
import type { Role } from '../../../domain/schemas/accessAdministration'
import { emptyRoleRow, type RolePlace, type RoleRow } from '../../../domain/rolePlaces'
import { roleName } from '../../../domain/accessRoles'

const props = defineProps<{ roles: readonly Role[], places: readonly RolePlace[] }>()
const rows = defineModel<RoleRow[]>({ required: true })

const add = (): void => { rows.value = [...rows.value, emptyRoleRow(props.places)] }
const remove = (index: number): void => { rows.value = rows.value.filter((_, at) => at !== index) }
</script>

<template>
  <div
    class="role-rows"
    data-testid="role-rows"
  >
    <div
      v-for="(row, index) in rows"
      :key="index"
      class="role-rows__row"
    >
      <select
        v-model="row.role"
        class="input"
        aria-label="Role"
      >
        <option
          v-for="role in roles"
          :key="role.id"
          :value="role.id"
        >
          {{ roleName(role.name) }}
        </option>
      </select>
      <select
        v-model="row.place"
        class="input"
        aria-label="Place"
      >
        <option
          v-for="place in places"
          :key="place.key"
          :value="place.key"
        >
          {{ place.label }}
        </option>
      </select>
      <input
        v-model="row.until"
        class="input"
        type="date"
        aria-label="Until"
      >
      <button
        type="button"
        class="btn btn--small"
        :aria-label="`Remove row ${index + 1}`"
        @click="remove(index)"
      >
        ×
      </button>
    </div>
    <button
      type="button"
      class="btn btn--link"
      @click="add"
    >
      + another role
    </button>
  </div>
</template>

<style scoped src="../../styles/accessPages.css"></style>
<style scoped>
.role-rows { display: flex; flex-direction: column; gap: 6px; align-items: flex-start; }
.role-rows__row { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }
</style>
