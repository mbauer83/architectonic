<script setup lang="ts">
/**
 * Drawing up a new diagram: its name, home, type, viewpoint and purpose, what it takes and how it is drawn, a
 * preview, and the write. One form, used by the page that creates a diagram and by the dialog a canvas opens.
 *
 * *seed*: entities to start with, by id — what was selected where the form was opened. Each is taken where the
 * model holds it and the type draws its kind; the others are named, not taken.
 */
import { inject, ref, computed, onMounted, watch } from 'vue'
import DiagramHomeSelect from './DiagramHomeSelect.vue'
import { homeForCreate } from './ArtifactHomeSelect.helpers'
import { Effect } from 'effect'
import { modelServiceKey } from '../keys'
import type { DiagramPreviewResult, WriteResult, ViewpointSummary } from '../../domain'
import EntitySelectionList from './EntitySelectionList.vue'
import { withDisplayLabel } from '../lib/archimateDisplayLabels'
import { useDiagramIcons } from '../composables/useDiagramIcons'
import { useDiagramTypeUiConfig } from '../composables/useDiagramTypeUiConfig'
import EntityPickerInput from './EntityPickerInput.vue'
import DiagramTypeSelect from './DiagramTypeSelect.vue'
import DiagramTypeConfigPanel from './DiagramTypeConfigPanel.vue'
import DiagramPreviewPane from './DiagramPreviewPane.vue'
import DiagramGroupingsEditor from './DiagramGroupingsEditor.vue'
import ViewpointSelect from './ViewpointSelect.vue'
import { findViewpointBySlug } from './ViewpointSelect.helpers'
import { useDiagramTypeCapabilities } from '../composables/useDiagramTypeCapabilities'
import { useDiagramMembersDraft } from '../composables/useDiagramMembersDraft'
import { useDiagramSeed } from '../composables/useDiagramSeed'
import { loadViewpointSummaries } from '../lib/viewpointSummary'
import DiagramPurposeFields from './DiagramPurposeFields.vue'
import { useDiagramPurposeDraft } from '../composables/useDiagramPurposeDraft'
import DiagramRenderingOptions from './DiagramRenderingOptions.vue'
import { useDiagramRenderingOptions } from '../composables/useDiagramRenderingOptions'

const props = defineProps<{ initialType?: string; seed?: readonly string[] }>()
const emit = defineEmits<{ created: [artifactId: string] }>()
const svc = inject(modelServiceKey)!
const home = ref('')

const name = ref('')
const diagramType = ref(props.initialType ?? 'archimate-business')
const uiConfig = useDiagramTypeUiConfig(svc, diagramType)
const typeCan = useDiagramTypeCapabilities(svc)
const diagramEntities = ref<Record<string, unknown>>({})
const viewpoints = ref<ViewpointSummary[]>([])
const viewpointSlug = ref<string | null>(null)
const purpose = useDiagramPurposeDraft()
const drawing = useDiagramRenderingOptions(svc, diagramType)
let _lastSuggestedName = ''

const loadViewpoints = async () => {
  viewpoints.value = await loadViewpointSummaries(svc.listViewpointDefinitions())
}

const mergeDiagramEntities = (patch: Record<string, unknown>) => {
  diagramEntities.value = { ...diagramEntities.value, ...patch }
  // Auto-suggest name when scope entity is set for C4 diagrams
  const scopeName = typeof patch._scope_entity_name === 'string' ? patch._scope_entity_name : ''
  if (scopeName && uiConfig.value?.label) {
    const suggested = `${scopeName} — ${uiConfig.value.label}`
    if (!name.value || name.value === _lastSuggestedName) {
      name.value = suggested
      _lastSuggestedName = suggested
    }
  }
  preview.value = null
  previewClean.value = false
}

const setDiagramEntities = (next: Record<string, unknown>) => {
  diagramEntities.value = next
  preview.value = null
  previewClean.value = false
}

const {
  includedEntities, includedEntityIds, includedConnIds, allModelConns, expandedConnectionEntityIds,
  expandedRelatedEntityIds, selectionRows, relatedEntitiesById, authoredGroupings, groupingCandidates,
  groupingsForWrite, labelOfDrawing, addEntityOccurrence, removeEntityOccurrence, refreshDiscovery, addEntity,
  onAddMember, addRelatedEntity, removeEntity, toggleConnections, toggleRelated, toggleConnection,
} = useDiagramMembersDraft(svc, diagramType, viewpointSlug, diagramEntities, setDiagramEntities)
/** Whether the type's form takes a list of entities; one that draws its parts another way takes none. */
const takesEntities = computed(() => uiConfig.value?.entity_search_filter !== false)
const relabel = (instanceId: string, label: string | null) =>
  setDiagramEntities(withDisplayLabel(diagramEntities.value, instanceId, label))
const seeding = useDiagramSeed(svc, () => props.seed ?? [], diagramType, takesEntities, includedEntityIds, addEntity)
const iconStyles = computed(() => uiConfig.value?.icon_styles ?? [])
useDiagramIcons({ svc, diagramType, diagramEntities, write: setDiagramEntities, styles: iconStyles })


watch(name, () => {
  preview.value = null
  previewClean.value = false
})

const preview = ref<DiagramPreviewResult | null>(null)
const previewBusy = ref(false)
const previewError = ref<string | null>(null)
const previewClean = ref(false)
const previewIssues = ref<string[]>([])

const excludedEntityIds = computed(() => {
  const raw = diagramEntities.value._excluded_entity_ids
  return new Set<string>(Array.isArray(raw) ? (raw as unknown[]).map(String) : [])
})

const toggleExclusion = (entityId: string) => {
  const current = [...excludedEntityIds.value]
  const updated = current.includes(entityId)
    ? current.filter((id) => id !== entityId)
    : [...current, entityId]
  diagramEntities.value = { ...diagramEntities.value, _excluded_entity_ids: updated }
  previewClean.value = false
}

const mergedEntityIds = () => {
  const base = takesEntities.value ? includedEntities.value.map((e) => e.artifact_id) : []
  const mapped = (diagramEntities.value.entity_ids_mapped as string[] | undefined) ?? []
  return [...new Set([...base, ...mapped])]
}

const doPreview = () => {
  previewBusy.value = true
  previewError.value = null
  previewIssues.value = []
  void Effect.runPromise(
    svc.previewDiagram({
      diagram_type: diagramType.value,
      name: name.value,
      entity_ids: mergedEntityIds(),
      connection_ids: [...includedConnIds.value],
      diagram_entities: diagramEntities.value,
      authored_groupings: groupingsForWrite(),
      rendering_options: drawing.forWrite(),
    }),
  )
    .then((r) => {
      preview.value = r
      previewClean.value = true
      previewIssues.value = []
      previewBusy.value = false
    })
    .catch((e) => { previewError.value = String(e); previewBusy.value = false })
}

const createBusy = ref(false)
const createError = ref<string | null>(null)

const writeFailureMessage = (result: WriteResult): string => {
  // No cast: `verification` is typed now, so the issue messages are reachable directly.
  const issues = result.verification?.issues.map((issue) => issue.message).filter(Boolean) ?? []
  if (issues.length) return issues.join(' | ')
  return result.content ?? 'Verification failed — check warnings'
}

const doCreate = () => {
  createBusy.value = true
  createError.value = null
  const selectedViewpoint = findViewpointBySlug(viewpoints.value, viewpointSlug.value)
  void Effect.runPromise(
    svc.createDiagram({
      diagram_type: diagramType.value,
      name: name.value,
      group: homeForCreate(home.value),
      entity_ids: mergedEntityIds(),
      connection_ids: [...includedConnIds.value],
      diagram_entities: diagramEntities.value,
      authored_groupings: groupingsForWrite(),
      viewpoint: selectedViewpoint ? { slug: selectedViewpoint.slug, version: selectedViewpoint.version } : null,
      rendering_options: drawing.forWrite(),
      ...purpose.forWrite(),
      dry_run: false,
    }),
  )
    .then((r) => {
      createBusy.value = false
      if (r.wrote) emit('created', r.artifact_id)
      else createError.value = writeFailureMessage(r)
    })
    .catch((e) => { createBusy.value = false; createError.value = String(e) })
}


onMounted(() => { void refreshDiscovery(); void loadViewpoints() })
watch(viewpointSlug, () => { void refreshDiscovery() })
watch(diagramType, () => {
  diagramEntities.value = {}
  drawing.seed(undefined)
  preview.value = null
  previewClean.value = false
  void refreshDiscovery()
})
</script>

<template>
  <div class="columns">
    <section class="card form-col">
      <div class="form-row">
        <label class="lbl">Name <span class="req">*</span></label>
        <input
          v-model="name"
          class="inp"
          placeholder="Diagram name"
        >
      </div>

      <DiagramHomeSelect v-model="home" />

      <div class="form-row">
        <label class="lbl">Diagram Type</label>
        <DiagramTypeSelect
          v-model="diagramType"
          data-testid="new-diagram-type"
        />
      </div>

      <div class="form-row">
        <label class="lbl">Viewpoint</label>
        <ViewpointSelect
          v-model="viewpointSlug"
          :viewpoints="viewpoints"
          :diagram-type="diagramType"
        />
      </div>

      <DiagramPurposeFields
        v-model:stakeholders="purpose.state.stakeholders"
        v-model:concerns="purpose.state.concerns"
        :names="purpose.state.names"
      />

      <DiagramRenderingOptions
        :options="drawing.offered.value"
        :value-of="drawing.valueOf"
        @choose="(optionName, value) => { drawing.choose(optionName, value); previewClean = false }"
      />

      <DiagramTypeConfigPanel
        :ui-config="uiConfig"
        :diagram-entities="diagramEntities"
        :entities="includedEntities"
        :derived-entities="preview?.derived_entities"
        @diagram-entities-change="mergeDiagramEntities"
      />

      <div
        v-if="takesEntities"
        class="form-row"
      >
        <label class="lbl">Add Entities</label>
        <EntityPickerInput
          :diagram-type="diagramType"
          :viewpoint="viewpointSlug ?? undefined"
          @select="addEntity"
        />
      </div>

      <div
        v-if="takesEntities && includedEntities.length"
        class="form-row"
      >
        <label class="lbl">Included Entities ({{ includedEntities.length }})</label>
        <EntitySelectionList
          :rows="selectionRows"
          :candidate-connections="[...allModelConns.values()]"
          :included-entity-ids="[...includedEntityIds]"
          :included-connection-ids="[...includedConnIds]"
          :related-entities-by-id="relatedEntitiesById"
          :expanded-connection-entity-ids="[...expandedConnectionEntityIds]"
          :expanded-related-entity-ids="[...expandedRelatedEntityIds]"
          :diagram-entities="diagramEntities"
          :occurrences-supported="typeCan(diagramType, 'draws_occurrences')"
          :labels-supported="typeCan(diagramType, 'draws_occurrences')"
          :group-label-of="labelOfDrawing"
          @add-occurrence="addEntityOccurrence"
          @remove-occurrence="removeEntityOccurrence"
          @set-display-label="relabel"
          @toggle-connections="toggleConnections"
          @toggle-related="toggleRelated"
          @toggle-connection="toggleConnection"
          @add-related-entity="addRelatedEntity"
          @entity-action="removeEntity"
        />
      </div>

      <div class="form-row">
        <DiagramGroupingsEditor
          v-model="authoredGroupings"
          :candidates="groupingCandidates"
          :diagram-type="diagramType"
          :viewpoint="viewpointSlug ?? undefined"
          @add-member="onAddMember"
        />
      </div>

      <p
        v-if="seeding.left.value.length"
        class="warn"
        data-testid="seed-not-taken"
      >
        Not taken from the selection: {{ seeding.left.value.join(', ') }}.
      </p>
      <div
        v-if="createError"
        class="state-err"
      >
        {{ createError }}
      </div>

      <div class="actions">
        <button
          class="btn-preview"
          :disabled="previewBusy || !name.trim() || (takesEntities && !includedEntities.length)"
          @click="doPreview"
        >
          {{ previewBusy ? 'Rendering…' : 'Preview' }}
        </button>
        <button
          class="btn-create"
          :disabled="createBusy || !previewClean"
          :title="!previewClean ? 'Run preview first to enable create' : ''"
          @click="doCreate"
        >
          {{ createBusy ? 'Creating…' : 'Create Diagram' }}
        </button>
      </div>
    </section>

    <section class="card preview-col">
      <DiagramPreviewPane
        :preview="preview"
        :preview-busy="previewBusy"
        :preview-error="previewError"
        :preview-clean="previewClean"
        :preview-issues="previewIssues"
        :excluded-entity-ids="excludedEntityIds"
        :entity-search-filter="takesEntities"
        @toggle-exclusion="toggleExclusion"
      />
    </section>
  </div>
</template>
<style scoped src="./DiagramCreateForm.css"></style>
