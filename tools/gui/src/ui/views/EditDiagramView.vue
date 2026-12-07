<script setup lang="ts">
import { diagramDetailRoute, matrixEditRoute } from '../router/artifactRoutes'
import DiagramHomeSelect from '../components/DiagramHomeSelect.vue'
import { NO_COLLECTION, homeForMove } from '../components/ArtifactHomeSelect.helpers'
import { inject, ref, computed, onMounted, useTemplateRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Effect, Exit } from 'effect'
import { modelServiceKey, toastKey } from '../keys'
import type {
  DiagramContext, DiagramPreviewResult, WriteResult, EntityDisplayInfo,
} from '../../domain'
import type { RepoError } from '../../ports/ModelRepository'
import type { NotFoundError } from '../../domain'
import DiagramEditHeader from '../components/DiagramEditHeader.vue'
import DiagramEditViewpointBar from '../components/DiagramEditViewpointBar.vue'
import DiagramEditSidebar from '../components/DiagramEditSidebar.vue'
import DiagramPurposeFields from '../components/DiagramPurposeFields.vue'
import DiagramRenderingOptions from '../components/DiagramRenderingOptions.vue'
import DiagramGroupingsEditor from '../components/DiagramGroupingsEditor.vue'
import DiagramPreviewPanel from '../components/DiagramPreviewPanel.vue'
import DiagramSplitLayout from '../components/DiagramSplitLayout.vue'
import { useQuery } from '../composables/useQuery'
import { useMutation } from '../composables/useMutation'
import { usePanZoom } from '../composables/usePanZoom'
import { useDiagramEditSelection } from '../composables/useDiagramEditSelection'
import { useDiagramEditViewpoint } from '../composables/useDiagramEditViewpoint'
import { useDiagramPurposeDraft } from '../composables/useDiagramPurposeDraft'
import { useDiagramRenderingOptions } from '../composables/useDiagramRenderingOptions'
import { useDiagramTypeEntityData } from '../composables/useDiagramTypeEntityData'
import { useDiagramEditSvgOverlay } from '../composables/useDiagramEditSvgOverlay'
import { sanitizeDiagramSvg } from '../lib/svgSanitize'
import { useDiagramGroupings } from '../composables/useDiagramGroupings'
import { useDiagramIcons } from '../composables/useDiagramIcons'
import { useDiagramTypeUiConfig } from '../composables/useDiagramTypeUiConfig'

const svc = inject(modelServiceKey)!
const addToast = inject(toastKey)!
const route = useRoute()
const router = useRouter()

const diagramId = computed(() => route.params.artifactId as string)

const contextQuery = useQuery<DiagramContext, RepoError | NotFoundError>()
const svgQuery = useQuery<string, RepoError>()
const previewMutation = useMutation<DiagramPreviewResult, RepoError>()
const saveMutation = useMutation<WriteResult, RepoError>()

const diagramDetail = computed(() => contextQuery.data.value?.diagram ?? null)
const diagramType = computed(() => diagramDetail.value?.diagram_type)
const uiConfig = useDiagramTypeUiConfig(svc, diagramType)

// ── Viewpoint, and the diagram's own data ───────────────────────────────────

const {
  viewpoints, viewpointSlug, viewpointPinnedVersion, viewpointProjection, hideInsteadOfGhost,
  loadViewpoints, loadProjection, onSelectViewpoint, stalePin, doRePin, dismissViewpoint,
  forWrite: viewpointForWrite,
} = useDiagramEditViewpoint({ svc, diagramId, refreshDiscovery: () => { void selection.refreshDiscovery() } })
const purpose = useDiagramPurposeDraft()
const drawing = useDiagramRenderingOptions(svc, diagramType)
const {
  typeEntityData, mergeTypeEntityData, seedFromContext, setInstanceLabel,
} = useDiagramTypeEntityData(() => previewMutation.reset())

// Where the diagram is filed. Seeded from what it says, so an untouched control moves nothing.
const home = ref('')
watch(diagramDetail, (d) => {
  if (d) home.value = d.group === NO_COLLECTION ? '' : (d.group ?? '')
  if (d?.diagram_type === 'matrix') {
    void router.replace(matrixEditRoute(diagramId.value))
  }
})
const svgHtml = computed(() => svgQuery.data.value ? sanitizeDiagramSvg(svgQuery.data.value) : null)
const saveError = computed(() => {
  const r = saveMutation.result.value
  if (r && !r.wrote) return r.content ?? 'Verification failed'
  return saveMutation.errorMessage.value
})

// ── Pan / Zoom ────────────────────────────────────────────────────────────────

const viewport = useTemplateRef<HTMLElement>('viewport')
const { canvasStyle, isTransformed, resetView, onMouseDown } = usePanZoom(viewport)

// ── Selection + SVG overlay ──────────────────────────────────────────────────

const selection = useDiagramEditSelection({
  svc, diagramType, viewpointSlug, typeEntityData, mergeTypeEntityData,
})
const svgContainer = useTemplateRef<HTMLElement>('svgContainer')
useDiagramEditSvgOverlay({
  svgContainer,
  svgHtml,
  diagramType,
  diagramEntities: selection.diagramEntities,
  diagramConnections: selection.diagramConnections,
  typeEntityData,
  toRemoveEntityIds: selection.toRemoveEntityIds,
  toRemoveConnIds: selection.toRemoveConnIds,
  selectedNewConnIds: selection.selectedNewConnIds,
  isConnIncluded: selection.isConnIncluded,
  includedConnIds: selection.includedConnIds,
  viewpointProjection,
  hideInsteadOfGhost,
  toggleEntityRemoval: selection.toggleEntityRemoval,
  toggleConn: selection.toggleConn,
})

// ── Load ──────────────────────────────────────────────────────────────────────

const load = async () => {
  if (!diagramId.value) return
  selection.reset()
  previewMutation.reset(); saveMutation.reset()

  contextQuery.run(svc.getDiagramContext(diagramId.value))
  svgQuery.run(svc.getDiagramSvg(diagramId.value))

  const exit = await Effect.runPromiseExit(svc.getDiagramContext(diagramId.value))
  Exit.match(exit, {
    onSuccess: (context) => {
      selection.populateFromContext(context)
      seedFromContext(context)
      viewpointSlug.value = context.diagram.viewpoint?.slug ?? null
      viewpointPinnedVersion.value = context.diagram.viewpoint?.version ?? null
      purpose.seed(context.diagram)
      drawing.seed(context.diagram.rendering_options)
      void selection.refreshDiscovery()
      void loadProjection()
    },
    onFailure: () => {},
  })
}

onMounted(() => { void load(); void loadViewpoints() })
watch(diagramId, load)

// ── Preview / Save ────────────────────────────────────────────────────────────

const {
  groupings: authoredGroupings, candidates: groupingCandidates, forWrite: groupingsForWrite,
  addMember, labelOfDrawing, membersOf, placeBeside, seedOnce,
} = useDiagramGroupings(selection.effectiveEntitiesList, typeEntityData)
useDiagramIcons({
  svc, diagramType, diagramEntities: typeEntityData, write: mergeTypeEntityData,
  styles: computed(() => uiConfig.value?.icon_styles ?? []),
})
selection.useBoxPlacement(placeBeside)
seedOnce(diagramDetail)

/** Put an entity in a box: a new drawing if the diagram already draws it, then wire it to the box. */
const onAddMember = async (index: number, entity: EntityDisplayInfo) => {
  const { memberId, isNew } = selection.drawingForBox(entity)
  if (isNew) await selection.addEntity(entity)
  addMember(index, memberId)
  selection.wireIntoGroup(entity, memberId, membersOf(index))
}
const finalEntityIds = selection.finalEntityIds


const doPreview = () => {
  if (!diagramDetail.value) return
  void previewMutation.run(svc.previewDiagram({
    diagram_type: diagramDetail.value.diagram_type,
    name: diagramDetail.value.name,
    entity_ids: finalEntityIds.value,
    connection_ids: selection.finalConnIds.value,
    diagram_entities: typeEntityData.value,
    authored_groupings: groupingsForWrite(),
    rendering_options: drawing.forWrite(),
  }))
}

const doSave = async () => {
  if (!diagramDetail.value) return
  const exit = await saveMutation.run(svc.editDiagram(diagramId.value, {
    base_revision: diagramDetail.value.revision,
    diagram_type: diagramDetail.value.diagram_type,
    name: diagramDetail.value.name,
    group: homeForMove(home.value),
    entity_ids: finalEntityIds.value,
    connection_ids: selection.finalConnIds.value,
    diagram_entities: typeEntityData.value,
    authored_groupings: groupingsForWrite(),
    viewpoint: viewpointForWrite(),
    rendering_options: drawing.forWrite(),
    ...purpose.forWrite(),
    dry_run: false,
  }))
  if (!Exit.isSuccess(exit) || !exit.value.wrote) return
  addToast('Diagram saved')
  void router.push(diagramDetailRoute(diagramId.value))
}

const saveDisabled = computed(() => saveMutation.running.value || !previewMutation.result.value || !diagramDetail.value)
const saveTitle = computed(() => !previewMutation.result.value ? 'Run Preview first' : '')
</script>

<template>
  <div class="page">
    <DiagramEditHeader
      :diagram-name="diagramDetail?.name ?? null"
      :diagram-type-label="diagramDetail ? diagramDetail.diagram_type.replace('archimate-', '') : null"
      :loading="contextQuery.loading.value"
      :preview-running="previewMutation.running.value"
      :preview-disabled="previewMutation.running.value || !diagramDetail"
      :save-running="saveMutation.running.value"
      :save-disabled="saveDisabled"
      :save-title="saveTitle"
      @back="router.push(diagramDetailRoute(diagramId))"
      @preview="doPreview"
      @save="doSave"
    />

    <DiagramEditViewpointBar
      :viewpoints="viewpoints"
      :viewpoint-slug="viewpointSlug"
      :viewpoint-pinned-version="viewpointPinnedVersion"
      :stale-pin="stalePin"
      :hide-instead-of-ghost="hideInsteadOfGhost"
      @dismiss="dismissViewpoint"
      @repin="doRePin"
      @update:hide-instead-of-ghost="hideInsteadOfGhost = $event"
    />

    <!-- Wider than a detail sidebar: a row carries the glyph, name, box, Related count and controls. -->
    <DiagramSplitLayout
      :initial-width="480"
      :min-width="380"
      :max-width="760"
    >
      <template #canvas>
        <!-- One root: several would each become a grid item of the split layout. -->
        <div class="canvas-col">
          <div
            ref="viewport"
            class="img-container"
            @mousedown="onMouseDown"
            @dblclick="resetView"
          >
            <div :style="canvasStyle">
              <div
                v-if="svgQuery.loading.value"
                class="no-img"
              >
                Rendering SVG…
              </div>
              <div
                v-else-if="svgQuery.errorMessage.value"
                class="no-img err-txt"
              >
                {{ svgQuery.errorMessage.value }}
              </div>
              <div
                v-else-if="svgHtml"
                ref="svgContainer"
                class="svg-wrap"
                v-html="svgHtml"
              />
              <div
                v-else
                class="no-img"
              >
                No diagram rendered.
              </div>
            </div>
            <button
              v-if="isTransformed"
              class="reset-btn"
              @click.stop="resetView"
            >
              ⊙ Reset
            </button>
            <div class="zoom-hint">
              Click entity to mark for removal · Click connection to toggle · Scroll/drag to navigate
            </div>
          </div>

          <DiagramHomeSelect
            v-model="home"
            class="home-slot"
          />

          <DiagramPurposeFields
            v-model:stakeholders="purpose.state.stakeholders"
            v-model:concerns="purpose.state.concerns"
            :names="purpose.state.names"
            class="purpose-slot"
          />

          <DiagramRenderingOptions
            :options="drawing.offered.value"
            :value-of="drawing.valueOf"
            class="purpose-slot"
            @choose="(name, value) => { drawing.choose(name, value); previewMutation.reset() }"
          />

          <div class="groupings-slot">
            <DiagramGroupingsEditor
              v-model="authoredGroupings"
              :candidates="groupingCandidates"
              :diagram-type="diagramType"
              :viewpoint="viewpointSlug ?? undefined"
              @add-member="onAddMember"
            />
          </div>
        </div>
      </template>

      <template #sidebar>
        <DiagramEditSidebar
          :viewpoints="viewpoints"
          :viewpoint-slug="viewpointSlug"
          :ui-config="uiConfig"
          :diagram-type="diagramType"
          :effective-entity-ids="selection.effectiveEntityIds.value"
          :type-entity-data="typeEntityData"
          :effective-entities-list="selection.effectiveEntitiesList.value"
          :diagram-connections="selection.diagramConnections.value"
          :derived-entities="previewMutation.result.value?.derived_entities ?? selection.derivedEntities.value"
          :diagram-id="diagramId"
          :selection-rows="selection.selectionRows.value"
          :candidate-connections="[...selection.allModelConns.value.values()]"
          :final-conn-ids="selection.finalConnIds.value"
          :related-entities-by-id="selection.relatedEntitiesById.value"
          :expanded-connection-entity-ids="[...selection.expandedConnectionEntityIds.value]"
          :expanded-related-entity-ids="[...selection.expandedRelatedEntityIds.value]"
          :group-label-of="labelOfDrawing"
          :drawn-labels="selection.drawnLabels.value"
          :to-remove-entities="selection.toRemoveEntities.value"
          :preview-running="previewMutation.running.value"
          :preview-disabled="previewMutation.running.value || !diagramDetail"
          :save-running="saveMutation.running.value"
          :save-disabled="saveDisabled"
          :save-title="saveTitle"
          :save-error="saveError"
          @update:viewpoint-slug="viewpointSlug = $event"
          @select-viewpoint="onSelectViewpoint"
          @add-entity="selection.addEntity"
          @add-related-entity="selection.addRelatedEntity"
          @diagram-entities-change="mergeTypeEntityData"
          @diagram-connections-change="selection.diagramConnections.value = $event"
          @add-occurrence="selection.addEntityOccurrence"
          @remove-occurrence="selection.removeEntityOccurrence"
          @set-display-label="setInstanceLabel"
          @toggle-connections="selection.toggleConnections"
          @toggle-related="selection.toggleRelated"
          @toggle-connection="selection.toggleConn"
          @entity-action="selection.handleEntityAction"
          @restore-entity="selection.toggleEntityRemoval"
          @preview="doPreview"
          @save="doSave"
        />
      </template>
    </DiagramSplitLayout>

    <DiagramPreviewPanel
      :running="previewMutation.running.value"
      :error-message="previewMutation.errorMessage.value"
      :result="previewMutation.result.value"
    />
  </div>
</template>

<style scoped>
/* The sidebar is sticky and has its column to itself: a sticky item slides within its grid
   container, so anything beneath it in its own column is something it would cover. */
.canvas-col { min-width: 0; }
.home-slot { margin-top: 12px; }
.purpose-slot { margin-top: 10px; }
.groupings-slot { margin-top: 10px; }
.page { max-width: 100%; }

.img-container {
  position: relative; overflow: hidden; background: var(--paper);
  border: 1px solid var(--border); border-radius: 8px; min-height: 500px;
  cursor: grab; user-select: none;
}
.img-container:active { cursor: grabbing; }
.no-img { padding: 60px 40px; text-align: center; color: var(--on-paper); font-size: 13px; }
.err-txt { color: var(--danger); }

.svg-wrap :deep(svg) { display: block; max-width: none; }
.svg-wrap :deep([data-entity-id]) { cursor: pointer; }
.svg-wrap :deep([data-entity-id]:hover) polygon,
.svg-wrap :deep([data-entity-id]:hover) rect { stroke: #ef4444 !important; stroke-width: 2 !important; }
.svg-wrap :deep(a[data-entity-id]:hover) text { fill: #ef4444 !important; }
.svg-wrap :deep(rect[data-entity-id]:hover),
.svg-wrap :deep(polygon[data-entity-id]:hover) { stroke: #ef4444 !important; stroke-width: 2 !important; }
.svg-wrap :deep(.svg-remove) { opacity: 0.4; }
.svg-wrap :deep(.svg-remove) polygon,
.svg-wrap :deep(.svg-remove) rect,
.svg-wrap :deep(.svg-remove) path { stroke: #ef4444 !important; stroke-width: 2.5 !important; }
.svg-wrap :deep([data-conn-id]) { cursor: pointer; }
.svg-wrap :deep([data-conn-id]:hover) path,
.svg-wrap :deep([data-conn-id]:hover) polygon { stroke: #6366f1 !important; stroke-width: 2 !important; }
.svg-wrap :deep(.svg-viewpoint-ghosted) { opacity: 0.3; filter: grayscale(60%); }
.svg-wrap :deep(.svg-viewpoint-hidden) { display: none; }

.reset-btn { position: absolute; top: 8px; right: 8px; padding: 4px 10px; background: var(--overlay); border: 1px solid var(--border-strong); border-radius: 5px; font-size: 12px; cursor: pointer; color: var(--text-2); }
.reset-btn:hover { background: var(--surface); }
.zoom-hint { position: absolute; bottom: 6px; left: 50%; transform: translateX(-50%); font-size: 11px; color: var(--muted); background: var(--overlay); padding: 2px 8px; border-radius: 4px; pointer-events: none; white-space: nowrap; }
</style>
