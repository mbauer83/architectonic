<script setup lang="ts">
import { computed, defineAsyncComponent } from 'vue'
import type { EntityAttributeDescriptor } from '../../domain'
import {
  attributeValidationError, inputTypeForFormat, placeholderForFormat,
} from '../lib/attributeValidation'

// Async to break the TypedPropertyInput ⇄ ArrayPropertyInput import cycle (an array's items
// are themselves typed inputs). The recursion terminates — item types are never `array`.
const ArrayPropertyInput = defineAsyncComponent(() => import('./ArrayPropertyInput.vue'))

const props = defineProps<{
  modelValue: string
  descriptor: EntityAttributeDescriptor
  required?: boolean
  placeholder?: string
  /** Whether it may not be changed here (a canvas's Properties panel says why beside it). */
  disabled?: boolean
  /** What an enumeration's values read as, where that is not the value itself (a part's name for its id). */
  optionLabels?: Readonly<Record<string, string>>
  /** The field's name, carried by a boolean's checkbox in place of "true"/"false" (a canvas's Properties panel). */
  label?: string
}>()

const emit = defineEmits<{
  'update:modelValue': [value: string]
}>()

const isEnum = computed(() => Boolean(props.descriptor.enum?.length))
const isBoolean = computed(() => props.descriptor.type === 'boolean')
const isArray = computed(() => props.descriptor.type === 'array')
const isNumeric = computed(
  () => props.descriptor.type === 'integer' || props.descriptor.type === 'number',
)
// A declared format can ask for its own control — a date picker whose value is already the shape
// the backend enforces. Where it asks for none, the type's control stands and the format shows up
// as validation and a hint instead.
const formatInputType = computed(() => inputTypeForFormat(props.descriptor.format))
const formatPlaceholder = computed(() => placeholderForFormat(props.descriptor.format))

const step = computed(() => {
  if (props.descriptor.type === 'integer') return 1
  if (props.descriptor.type === 'number') return 'any'
  return undefined
})

const numMin = computed(() => {
  const c = props.descriptor.constraints
  if (!c) return undefined
  return c.minimum ?? c.exclusiveMinimum
})

const numMax = computed(() => {
  const c = props.descriptor.constraints
  if (!c) return undefined
  return c.maximum ?? c.exclusiveMaximum
})

const validationError = computed(
  () => attributeValidationError(props.descriptor, props.modelValue, props.required ?? false),
)
</script>

<template>
  <div class="typed-prop-input">
    <!-- enum → select -->
    <select
      v-if="isEnum"
      class="prop-value"
      :value="modelValue"
      :disabled="disabled"
      @change="emit('update:modelValue', ($event.target as HTMLSelectElement).value)"
    >
      <option
        v-if="!required"
        value=""
      >
        —
      </option>
      <option
        v-for="opt in descriptor.enum"
        :key="opt"
        :value="opt"
      >
        {{ optionLabels?.[opt] ?? opt }}
      </option>
    </select>

    <!-- boolean → checkbox -->
    <label
      v-else-if="isBoolean"
      class="bool-label"
    >
      <input
        type="checkbox"
        :checked="modelValue === 'true'"
        :disabled="disabled"
        @change="emit('update:modelValue', ($event.target as HTMLInputElement).checked ? 'true' : 'false')"
      >
      <span class="bool-value">{{ label ?? (modelValue === 'true' ? 'true' : 'false') }}</span>
    </label>

    <!-- array → add/remove/reorder list editor, each item typed by the item schema -->
    <ArrayPropertyInput
      v-else-if="isArray"
      :model-value="modelValue"
      :descriptor="descriptor"
      @update:model-value="emit('update:modelValue', $event)"
    />

    <!-- integer / number → number input -->
    <input
      v-else-if="isNumeric"
      class="prop-value"
      type="number"
      :step="step"
      :min="numMin"
      :max="numMax"
      :value="modelValue"
      :placeholder="placeholder ?? descriptor.type"
      @input="emit('update:modelValue', ($event.target as HTMLInputElement).value)"
    >

    <!-- string (default) → text input, or the control the declared format asks for -->
    <input
      v-else
      class="prop-value"
      :type="formatInputType ?? 'text'"
      :value="modelValue"
      :disabled="disabled"
      :placeholder="placeholder ?? formatPlaceholder ?? ''"
      :pattern="descriptor.constraints?.pattern"
      :minlength="descriptor.constraints?.minLength"
      :maxlength="descriptor.constraints?.maxLength"
      @input="emit('update:modelValue', ($event.target as HTMLInputElement).value)"
    >

    <span
      v-if="validationError"
      class="prop-validation-error"
    >{{ validationError }}</span>
  </div>
</template>

<style scoped>
/* Self-contained: hosts embed this in scoped templates whose CSS cannot reach these
   elements, so the input owns its look and stays consistent on every form. */
.typed-prop-input { flex: 2; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
.prop-value {
  width: 100%; padding: 6px 8px; border: 1px solid var(--border-strong); border-radius: 6px;
  font-size: 12px; color: var(--text-2); background: var(--surface); outline: none; box-sizing: border-box;
}
.prop-value:focus { border-color: var(--accent); }
select.prop-value { cursor: pointer; }
.prop-value--array { resize: vertical; font-family: inherit; }
.bool-label { display: inline-flex; align-items: center; gap: 6px; padding: 6px 0; cursor: pointer; }
.bool-value { font-size: 12px; color: var(--text-2); }
.prop-validation-error { font-size: 11px; color: var(--danger); }
</style>
