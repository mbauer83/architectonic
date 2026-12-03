<script setup lang="ts">
/**
 * The Properties panel of a structure canvas (CC-L8, SQ-8, SQ-12, SQ-20): it follows the selection — the selected
 * thing's name as the heading, its kind as a tag at the top right, its fields below; "Nothing selected." otherwise.
 * Each field is the product's typed property input (`TypedPropertyInput`), a binding the shared entity picker
 * (`EntityBindingPicker`); every edit is one step of the session, a typed text when it is left or `Enter`ed, a
 * choice that takes other things away once it is confirmed (`ask`, DT-7). What
 * the type's rules say about the selected thing (an advice such as A450) is one line here, never a dialog.
 *
 * Names no type: the sheet is the registered canvas's (`domain/canvasProperties.ts`).
 */
import { computed, ref, watch } from 'vue'
import type { Confirmation } from '../../domain/canvasMenu'
import type { PropertiesSheet, PropertyField } from '../../domain/canvasProperties'
import type { EntityAttributeDescriptor } from '../../domain/schemas/entities'
import type { DiagramPartFinding } from '../../domain/schemas/diagramParts'
import type { PartCommand } from '../../ports/diagramWriteBodies'
import { useRememberedOpen } from '../composables/useRememberedOpen'
import EntityBindingPicker from './EntityBindingPicker.vue'
import TypedPropertyInput from './TypedPropertyInput.vue'
import { STORAGE_KEYS } from '../lib/applicationStorage'

const props = defineProps<{
  sheet: PropertiesSheet | null
  count: number
  node: string | null
  findings: readonly DiagramPartFinding[]
}>()
const emit = defineEmits<{ apply: [commands: readonly PartCommand[]]; ask: [question: Confirmation] }>()
/** Collapsible beside the picture, remembered in this browser like the Shapes panel (coordinator, part 2 Q2). */
const panel = useRememberedOpen(STORAGE_KEYS.propertiesPanel, true)

const said = computed(() => (props.node === null ? []
  : props.findings.filter((one) => one.severity !== 'error' && one.subjects.includes(props.node ?? ''))))

type Typed = Extract<PropertyField, { control: 'text' | 'choice' | 'check' }>
const isTyped = (field: PropertyField): field is Typed =>
  field.control === 'text' || field.control === 'choice' || field.control === 'check'

/** The descriptor the typed input reads: a choice is an enumeration of its values, a check a boolean. */
const descriptorOf = (field: Typed): EntityAttributeDescriptor => {
  switch (field.control) {
    case 'choice': return { type: 'string', enum: field.choices.map((one) => one.value) }
    case 'check': return { type: 'boolean' }
    case 'text': return { type: 'string' }
  }
}
const labelsOf = (field: Typed): Readonly<Record<string, string>> | undefined => (field.control === 'choice'
  ? Object.fromEntries(field.choices.map((one) => [one.value, one.label])) : undefined)
const valueOf = (field: Typed): string => (field.control === 'check' ? String(field.value) : field.value)

/** How many choices asked first: each draws the fields again, so a choice not yet taken is not shown as made. */
const asked = ref(0)
/** Text typed and not yet kept, by field: kept when the field is left or `Enter` is pressed. */
const drafts = ref<Readonly<Record<string, string>>>({})
watch(() => props.sheet, () => { drafts.value = {} })

const changed = (field: Typed, value: string) => {
  if (field.control === 'text') drafts.value = { ...drafts.value, [field.key]: value }
  else if (field.control === 'check') emit('apply', field.edit(value === 'true'))
  else {
    const choice = field.choices.find((one) => one.value === value)
    if (!choice || value === field.value) return
    if (!choice.asks) return emit('apply', choice.commands)
    // Asked first: the field shows the value it holds until the answer changes it.
    asked.value += 1
    emit('ask', choice.asks)
  }
}
const keep = (field: Typed) => {
  const draft = drafts.value[field.key]
  if (field.control !== 'text' || draft === undefined || draft === field.value) return
  drafts.value = Object.fromEntries(Object.entries(drafts.value).filter(([key]) => key !== field.key))
  emit('apply', field.edit(draft))
}
</script>

<template>
  <button
    v-if="!panel.open.value"
    type="button"
    class="folded"
    data-testid="canvas-properties-open"
    aria-label="Show the Properties panel"
    title="Show the Properties panel"
    @click="panel.toggle"
  >
    ‹ Properties
  </button>
  <aside
    v-else
    class="properties"
    data-testid="canvas-properties"
    aria-label="Properties"
  >
    <header class="head">
      <h3 data-testid="canvas-properties-heading">
        {{ sheet?.heading ?? (count > 1 ? `${count} selected` : 'Properties') }}
      </h3>
      <span
        v-if="sheet"
        class="kind"
        data-testid="canvas-properties-kind"
      >{{ sheet.kind }}</span>
      <button
        type="button"
        class="fold"
        data-testid="canvas-properties-fold"
        aria-label="Hide the Properties panel"
        title="Hide the Properties panel"
        @click="panel.toggle"
      >
        ›
      </button>
    </header>
    <p
      v-if="!sheet"
      class="none"
    >
      {{ count > 1 ? 'Right-click the selection, or press Menu, for what may be done to it together.'
        : 'Nothing selected.' }}
    </p>
    <p
      v-for="finding in said"
      :key="finding.code + finding.message"
      class="advice"
      data-testid="canvas-properties-advice"
    >
      ⓘ {{ finding.message }} <span class="code">{{ finding.code }} · {{ finding.severity }}</span>
    </p>
    <template v-if="sheet">
      <div
        v-for="field in sheet.fields"
        :key="`${field.key}:${asked}`"
        class="field"
        :data-field="field.key"
        @focusout="isTyped(field) && keep(field)"
        @keydown.enter="isTyped(field) && keep(field)"
      >
        <span
          v-if="field.control !== 'check'"
          class="label"
        >{{ field.label }}</span>
        <TypedPropertyInput
          v-if="isTyped(field)"
          :model-value="drafts[field.key] ?? valueOf(field)"
          :descriptor="descriptorOf(field)"
          :option-labels="labelsOf(field)"
          :label="field.control === 'check' ? field.label : undefined"
          :disabled="field.control === 'check' && field.unavailable !== null"
          :required="field.control !== 'text'"
          @update:model-value="changed(field, $event)"
        />
        <EntityBindingPicker
          v-else-if="field.control === 'binding'"
          :entity-id="field.value ?? undefined"
          :accepted-types="[...field.accepts]"
          @pick="emit('apply', field.edit($event))"
        />
        <span
          v-else
          class="line"
        >{{ field.value }}</span>
        <span
          v-if="field.control === 'check' && field.unavailable"
          class="why"
        >ⓘ {{ field.unavailable }}</span>
      </div>
    </template>
  </aside>
</template>

<style scoped>
.properties { display: flex; flex-direction: column; gap: 10px; width: 240px; flex-shrink: 0; padding: 10px 12px;
  border: 1px solid var(--border); border-radius: 8px; background: var(--surface); align-self: flex-start; }
.head { display: flex; align-items: baseline; gap: 8px; }
.fold { padding: 0 4px; border: none; background: none; color: var(--text-muted); font-size: 16px; line-height: 1;
  cursor: pointer; }
.folded { flex-shrink: 0; align-self: flex-start; padding: 10px 4px; border: 1px solid var(--border);
  border-radius: 8px; background: var(--surface); color: var(--text-2); font-size: 12px; cursor: pointer;
  writing-mode: vertical-rl; }
.head h3 { flex: 1; margin: 0; font-size: 14px; overflow-wrap: anywhere; }
.kind { padding: 1px 6px; border-radius: 4px; background: var(--accent-soft, #eff6ff);
  color: var(--accent-strong, #1d4ed8); font-size: 11px; white-space: nowrap; }
.none { margin: 0; color: var(--text-muted); font-size: 12px; }
.advice { margin: 0; padding: 6px 8px; border-radius: 6px; background: var(--accent-soft, #eff6ff); font-size: 12px; }
.code { color: var(--text-muted); font-size: 11px; }
.field { display: flex; flex-direction: column; gap: 3px; font-size: 12px; }
.label { font-weight: 600; color: var(--text-2); font-size: 11px; }
.why { color: var(--text-muted); font-size: 11px; }
.line { color: var(--text-2); }
</style>
