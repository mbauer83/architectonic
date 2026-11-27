<script setup lang="ts">
/**
 * The parts a canvas form covers, as checkboxes under a one-word legend ("Over"): the lifelines a note or a
 * reference spans (SQ-25, SQ-26). Shared by the parts choice and the diagram link form. Names no type.
 */
import type { PartCheck } from '../../domain/canvasMenu'

defineProps<{ legend: string; parts: readonly PartCheck[] }>()
const checked = defineModel<readonly string[]>({ required: true })

const toggle = (id: string) => {
  checked.value = checked.value.includes(id) ? checked.value.filter((one) => one !== id) : [...checked.value, id]
}
</script>

<template>
  <fieldset class="parts">
    <legend>{{ legend }}</legend>
    <label
      v-for="part in parts"
      :key="part.id"
    >
      <input
        type="checkbox"
        :checked="checked.includes(part.id)"
        @change="toggle(part.id)"
      >
      {{ part.label }}
    </label>
  </fieldset>
</template>

<style scoped>
.parts { display: flex; flex-wrap: wrap; gap: 4px 12px; margin: 0; padding: 4px 6px; border: 1px solid var(--hair);
  border-radius: 5px; font-size: 12px; }
.parts legend { padding: 0 4px; color: var(--muted); font-size: 11px; }
</style>
