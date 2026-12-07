<script setup lang="ts">
/** How the diagram is drawn: one choice per rendering option its type declares, built from the declaration. */
import type { RenderingOption } from '../../domain/schemas/diagramStructure'

defineProps<{
  options: readonly RenderingOption[]
  valueOf: (option: RenderingOption) => string
}>()
const emit = defineEmits<{ choose: [name: string, value: string] }>()
</script>

<template>
  <section
    v-if="options.length"
    class="rendering-options"
    data-testid="diagram-rendering-options"
  >
    <h4>Drawing</h4>
    <label
      v-for="option in options"
      :key="option.name"
      class="option"
      :title="option.description"
    >
      <span class="label">{{ option.label }}</span>
      <select
        :value="valueOf(option)"
        :data-testid="`rendering-option-${option.name}`"
        @change="emit('choose', option.name, ($event.target as HTMLSelectElement).value)"
      >
        <option
          v-for="value in option.values"
          :key="value.value"
          :value="value.value"
        >
          {{ value.label }}
        </option>
      </select>
    </label>
  </section>
</template>

<style scoped>
.rendering-options { margin: 12px 0; }
.rendering-options h4 { margin: 0 0 6px; font-size: 13px; }
.option { display: flex; align-items: center; gap: 8px; margin: 4px 0; font-size: 12px; }
.label { min-width: 110px; color: var(--muted); }
</style>
