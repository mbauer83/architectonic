<script setup lang="ts">
/**
 * "Add connection" form for one type-group in ConnectionsPanel: connection-type/
 * specialization pickers, target search, description, and source/target multiplicity.
 * Fully self-contained — injects the model service, loads the ontology pair and manages
 * its own add-mutation state; the parent mounts/unmounts this per `addingFor` type key and
 * listens for `added`/`cancel`.
 */
import { computed, inject, ref, toRef, watch } from 'vue'
import { Exit } from 'effect'
import { modelServiceKey } from '../keys'
import type { AuthoringGuidance, OntologyPair, WriteResult } from '../../domain'
import type { RepoError } from '../../ports/ModelRepository'
import { useQuery } from '../composables/useQuery'
import { useMutation } from '../composables/useMutation'
import { useConnectionMetadata } from '../composables/useConnectionMetadata'
import { metadataWireValues } from '../lib/connectionMetadataValues'
import { multiplicityProblem } from '../../domain/multiplicity'
import { refusalReason, relationshipTypeChoices } from '../../domain/relationshipTypeChoices'
import { connectionTypeLabel } from '../../domain/connectionTypeLabel'
import ConnectionMetadataFields from './ConnectionMetadataFields.vue'
import DerivedMark from './DerivedMark.vue'
import EntitySearchInput from './EntitySearchInput.vue'

const props = defineProps<{
  entityId: string
  entityType: string
  typeKey: string
  direction: 'outgoing' | 'incoming' | 'symmetric'
  /** The entity is the enterprise repository's: the relation is added in place, by the admin write. */
  enterprise?: boolean
  symmetricConnTypes: ReadonlySet<string>
  guidance: AuthoringGuidance | null
  /** Pre-seed the target/type pickers — e.g. materializing a derived relationship into
   * a real connection, where the source/target/type are already known and only need
   * confirming, not searching for. Left unset, the form starts empty as before. */
  initialTarget?: { id: string; name: string }
  initialConnType?: string
  initialDescription?: string
}>()
const emit = defineEmits<{ added: []; cancel: [] }>()

const svc = inject(modelServiceKey)!

const selectedTarget = ref<{ id: string; name: string } | null>(props.initialTarget ?? null)
const connTypeSelected = ref(props.initialConnType ?? '')
const descInput = ref(props.initialDescription ?? '')
const srcMultInput = ref('')
const tgtMultInput = ref('')
const specSelected = ref('')

const { schemaInfo, specializationOptions, hasProfile, quarantine } = useConnectionMetadata(
  toRef(props, 'guidance'), connTypeSelected, specSelected,
)
const metadataValues = ref<Record<string, string>>({})

// Create RESETS on any (type, specialization) change: a different pair is a different schema, so
// carrying values across would carry attributes the new pair may not declare. Rows are rebuilt
// from the new schema's defaults, exactly as on the entity create form.
const rebuildMetadataRows = () => {
  const info = schemaInfo.value
  const next: Record<string, string> = {}
  for (const key of info?.properties ?? []) next[key] = info?.descriptors[key]?.default ?? ''
  metadataValues.value = next
}

watch(schemaInfo, rebuildMetadataRows, { immediate: true })
watch(connTypeSelected, () => { specSelected.value = '' })

const metadataRequiredMissing = computed(() =>
  (schemaInfo.value?.required ?? []).some((key) => !metadataValues.value[key]?.trim()),
)

/** Only non-empty values are sent: an untouched optional attribute is absent, not blank. */
const metadataBody = computed((): Record<string, unknown> | undefined => {
  const values = metadataWireValues(metadataValues.value, schemaInfo.value?.descriptors ?? {})
  return Object.keys(values).length ? values : undefined
})

const srcMultError = computed(() => multiplicityProblem(srcMultInput.value))
const tgtMultError = computed(() => multiplicityProblem(tgtMultInput.value))

const pairQuery = useQuery<OntologyPair, RepoError>()
const addMutation = useMutation<WriteResult, RepoError>()

/** What the ontology answers for the pair, narrowed to the section's own types: the offered ones a
 * model may store — a derived one among them marked — and the derived ones it may not, with the reason. */
const choices = computed(() => {
  const pair = pairQuery.data.value
  if (!pair) return { offered: [], refused: [] }
  return relationshipTypeChoices(
    pair, props.direction === 'symmetric' ? (type) => props.symmetricConnTypes.has(type) : undefined,
  )
})
const connTypeOptions = computed((): string[] => choices.value.offered.map((choice) => choice.type))
const selectedChoice = computed(() => choices.value.offered.find((choice) => choice.type === connTypeSelected.value))

watch(() => pairQuery.data.value, (pair) => {
  if (!pair || props.initialConnType) return
  const types = connTypeOptions.value
  if (types.length === 1) connTypeSelected.value = types[0]
  else if (props.direction === 'symmetric') connTypeSelected.value = 'archimate-association'
})

const addBlocked = computed(() =>
  !selectedTarget.value || !connTypeSelected.value || !!srcMultError.value || !!tgtMultError.value
  || addMutation.running.value || quarantine.value.quarantined || metadataRequiredMissing.value,
)

const addBlockedTitle = computed(() => {
  if (quarantine.value.quarantined) return 'Resolve the schema conflict shown above before adding'
  return metadataRequiredMissing.value ? 'Fill in all required metadata attributes first' : undefined
})

const addError = computed(() =>
  addMutation.result.value?.wrote === false
    ? (addMutation.result.value.content ?? 'Verification failed')
    : addMutation.errorMessage.value,
)

// The pair in the order the relationship will run: an incoming one starts at the other type.
pairQuery.run(props.direction === 'incoming'
  ? svc.getOntologyPair(props.typeKey, props.entityType)
  : svc.getOntologyPair(props.entityType, props.typeKey))

const onSelectTarget = (id: string, name: string) => {
  selectedTarget.value = { id, name }
}

const confirmAdd = () => {
  if (!selectedTarget.value || !connTypeSelected.value) return
  const isIncoming = props.direction === 'incoming'
  const source = isIncoming ? selectedTarget.value.id : props.entityId
  const target = isIncoming ? props.entityId : selectedTarget.value.id
  const addFn = props.enterprise ? svc.adminAddConnection : svc.addConnection
  void addMutation.run(addFn({
    source_entity: source,
    connection_type: connTypeSelected.value,
    target_entity: target,
    description: descInput.value.trim() || undefined,
    src_multiplicity: srcMultInput.value.trim() || undefined,
    tgt_multiplicity: tgtMultInput.value.trim() || undefined,
    specializations: specSelected.value ? [specSelected.value] : undefined,
    metadata: metadataBody.value,
    dry_run: false,
  })).then((exit) => Exit.match(exit, {
    onSuccess: (r) => { if (r.wrote) emit('added') },
    onFailure: () => {},
  }))
}
</script>

<template>
  <div class="add-form">
    <div
      v-if="connTypeOptions.length"
      class="add-row"
    >
      <select
        v-model="connTypeSelected"
        class="conn-type-select"
      >
        <option
          value=""
          disabled
        >
          Select connection type...
        </option>
        <option
          v-for="choice in choices.offered"
          :key="choice.type"
          :value="choice.type"
        >
          {{ connectionTypeLabel(choice.type) }}{{ choice.derived ? ' (derived)' : '' }}
        </option>
      </select>
    </div>
    <p
      v-if="selectedChoice?.derived"
      class="type-note"
      data-testid="connection-type-derived"
    >
      <DerivedMark />
      {{ selectedChoice.follows ? `It stands for ${selectedChoice.follows}.` : 'The ontology lets a model store it.' }}
    </p>
    <details
      v-if="choices.refused.length"
      class="type-note"
      data-testid="connection-types-refused"
    >
      <summary>{{ choices.refused.length }} derived, not stored in the model</summary>
      <ul class="refused">
        <li
          v-for="choice in choices.refused"
          :key="choice.type"
        >
          <strong>{{ connectionTypeLabel(choice.type) }}</strong> — {{ refusalReason(choice) }}
        </li>
      </ul>
    </details>
    <div
      v-else
      class="state-msg"
    >
      Loading connection types...
    </div>
    <ConnectionMetadataFields
      v-model:specialization="specSelected"
      v-model:values="metadataValues"
      class="add-meta"
      :schema-info="schemaInfo"
      :specialization-options="specializationOptions"
      :has-profile="hasProfile"
      :quarantine="quarantine"
      :conn-type="connTypeSelected"
    />
    <div class="add-row">
      <EntitySearchInput
        :artifact-type="typeKey"
        placeholder="Search target entity..."
        @select="onSelectTarget"
      />
    </div>
    <div
      v-if="selectedTarget"
      class="selected-target"
    >
      Selected: <strong>{{ selectedTarget.name }}</strong>
    </div>
    <div class="add-row">
      <input
        v-model="descInput"
        class="desc-input"
        placeholder="Description (optional)"
      >
    </div>
    <div class="add-row add-row--mult">
      <label class="mult-label">source</label>
      <input
        v-model="srcMultInput"
        class="mult-input"
        :class="{ 'mult-input--error': srcMultError }"
        placeholder="e.g. 1..*"
        maxlength="20"
      >
      <span class="mult-sep">→</span>
      <label class="mult-label">target</label>
      <input
        v-model="tgtMultInput"
        class="mult-input"
        :class="{ 'mult-input--error': tgtMultError }"
        placeholder="e.g. 0..*"
        maxlength="20"
      >
      <span class="mult-hint">multiplicity range, e.g. 1, 0..1, 1..*, * (optional)</span>
    </div>
    <div
      v-if="srcMultError || tgtMultError"
      class="state-msg state-msg--error"
    >
      {{ srcMultError || tgtMultError }}
    </div>
    <div class="add-actions">
      <button
        class="cancel-btn"
        @click="emit('cancel')"
      >
        Cancel
      </button>
      <button
        class="add-confirm-btn"
        :disabled="addBlocked"
        :title="addBlockedTitle"
        @click="confirmAdd"
      >
        Add
      </button>
    </div>
    <div
      v-if="addError"
      class="state-msg state-msg--error"
    >
      {{ addError }}
    </div>
  </div>
</template>

<style scoped>
.state-msg { color: var(--muted); padding: 4px 0; font-size: 13px; }
.add-meta { margin-bottom: 6px; }
.type-note { margin: 0 0 6px; font-size: 11.5px; line-height: 1.4; color: var(--muted); }
.type-note summary { cursor: pointer; }
.refused { margin: 4px 0 0; padding-left: 16px; }
.state-msg--error { color: var(--danger); }
.mult-label { font-size: 11px; color: var(--muted); white-space: nowrap; }
.mult-input {
  width: 52px; padding: 4px 6px; border-radius: 4px; border: 1px solid var(--border-strong);
  font-size: 11px; font-family: monospace; outline: none;
}
.mult-input:focus { border-color: var(--accent); }
.mult-sep { color: var(--faint); font-size: 11px; margin: 0 2px; }
.mult-hint { font-size: 10px; color: var(--faint); margin-left: 4px; }

.add-form { margin-top: 8px; padding: 10px; background: var(--hover); border-radius: 6px; }
.add-row { display: flex; gap: 6px; margin-bottom: 6px; align-items: center; }
.add-row--mult { align-items: center; gap: 4px; }
.conn-type-select {
  flex: 1; padding: 6px 10px; border-radius: 6px; border: 1px solid var(--border-strong);
  font-size: 12px; outline: none; background: var(--surface);
}
.conn-type-select:focus { border-color: var(--accent); }
.desc-input {
  flex: 1; padding: 6px 10px; border-radius: 6px; border: 1px solid var(--border-strong);
  font-size: 12px; outline: none;
}
.desc-input:focus { border-color: var(--accent); }
.add-actions { display: flex; gap: 6px; justify-content: flex-end; margin-top: 4px; }
.add-confirm-btn {
  padding: 6px 14px; background: var(--accent); color: var(--on-accent); border: none;
  border-radius: 6px; font-size: 13px; font-weight: 500; cursor: pointer; white-space: nowrap;
}
.add-confirm-btn:disabled { opacity: 0.5; cursor: not-allowed; }
.add-confirm-btn:hover:not(:disabled) { background: var(--accent-strong); }
.cancel-btn {
  padding: 6px 14px; background: var(--soft); color: var(--text-2); border: 1px solid var(--border-strong);
  border-radius: 6px; font-size: 13px; cursor: pointer;
}
.cancel-btn:hover { background: var(--border); }
.selected-target { font-size: 12px; color: var(--text-2); margin-bottom: 4px; }
</style>
