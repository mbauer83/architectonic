<script setup lang="ts">
/**
 * The diagram page's panel beside the canvas: the entity list with its find field, the selection's
 * detail, and above them what the mode leads with — the reader's panel in view mode, the picker of
 * what to add in edit mode. Docked over the canvas in fullscreen (`FullscreenDock`): there in view mode once
 * something is selected, and in edit mode while the edit panel is open, as it is beside the canvas.
 *
 * Choosing an element in the list *finds* it in view mode — selects it and moves the window to it
 * (owner, Q21); in edit mode the list only selects, since the canvas's own selection is the shapes.
 */
import { computed, inject } from 'vue'
import type { DiagramContext, DiagramContextEntity, EditableMetadataSpec } from '../../domain'
import { modelServiceKey } from '../keys'
import { editableMetadataByEntityType, useDiagramTypeUiConfig } from '../composables/useDiagramTypeUiConfig'
import type { DiagramEditMode } from '../composables/useDiagramEditMode'
import type { useDiagramPageReader } from '../composables/useDiagramPageReader'
import type { useDiagramSvgSelection } from '../composables/useDiagramSvgSelection'
import DiagramEntitySidebar from './DiagramEntitySidebar.vue'
import DiagramMemberPicker from './DiagramMemberPicker.vue'
import { drawnByEntity, relationsDrawn } from '../../domain/layout/canvasComposition'
import DiagramReaderPanel from './DiagramReaderPanel.vue'
import FullscreenDock from './FullscreenDock.vue'

const props = defineProps<{
  context: DiagramContext | null
  entities: readonly DiagramContextEntity[]
  selection: ReturnType<typeof useDiagramSvgSelection>
  reader: ReturnType<typeof useDiagramPageReader>
  edit: DiagramEditMode
  editing: boolean
  fullscreenHost: HTMLElement | null
  isFullscreen: boolean
}>()

// The diagram type's editable-metadata config — the single source the detail panels derive their editable fields
// from. Fetched once per diagram type; keyed by entity type so a panel resolves its own without the page knowing
// any type names.
const uiConfig = useDiagramTypeUiConfig(inject(modelServiceKey)!, computed(() => props.context?.diagram.diagram_type))
const editableMetadataByType = computed<Record<string, EditableMetadataSpec>>(() =>
  editableMetadataByEntityType(uiConfig.value))

/** The label being typed for the selected line: the selection holds it, this panel edits it. */
const { edgeLabelInput } = props.selection
const editEdgeLabel = (text: string) => { edgeLabelInput.value = text }

const choose = (id: string) => {
  if (props.editing) props.selection.selectEntity(id)
  else props.reader.find(id)
}
</script>

<template>
  <FullscreenDock
    :fullscreen-host="fullscreenHost"
    :is-fullscreen="isFullscreen"
    :revealed="editing ? edit.panel.open.value : selection.hasSelection.value"
  >
    <DiagramEntitySidebar
      :list-folded="reader.reading.value"
      :entities="entities"
      :viewer-extension="selection.viewerExtension.value"
      :selected-id="selection.selectedId.value"
      :selected-connection="selection.selectedConnection.value"
      :selected-sub-part="selection.selectedSubPart.value"
      :selected-entity-record="selection.selectedEntityRecord.value"
      :editable-metadata-by-type="editableMetadataByType"
      :selection-token="selection.selectionToken.value"
      :entity-query="selection.entityQuery"
      :edge-label-input="selection.edgeLabelInput.value"
      :edge-label-error="selection.edgeLabelMutation.errorMessage.value"
      :metadata-error="selection.metadataMutation.errorMessage.value"
      @select-entity="selection.selectEntity($event)"
      @find="choose"
      @clear-connection="selection.clearConnection()"
      @clear-sub-part="selection.clearSubPart()"
      @update:edge-label-input="editEdgeLabel"
      @save-edge-label="selection.saveEdgeLabel()"
      @sub-part-save="selection.patchEntityMetadata($event)"
      @entity-meta-save="selection.patchEntityMetadata($event)"
      @entity-edited="selection.entityEdited()"
    >
      <template #lead>
        <DiagramMemberPicker
          v-if="editing && context"
          :context="context"
          :busy="edit.editing.loading.value || edit.editing.saving.value"
          :drawn="drawnByEntity(context, edit.session.state.value, edit.session.geometry.value)"
          :drawn-relations="relationsDrawn(context, edit.session.state.value)"
          @add="(entity) => edit.editing.add(entity.artifact_id, entity.name, entity.artifact_type)"
          @draw="(id) => edit.editing.drawRelation(id)"
          @select="edit.select"
          @outline="edit.outline"
          @outward="edit.escape"
        />
        <DiagramReaderPanel
          v-if="reader.reading.value"
          v-bind="reader.panel.value"
          v-on="reader.panelEvents"
        />
        <!-- Before anything is selected the Reading panel is not there, and nothing else said it would be.
             What it will follow, and whether there is a reading at all, is the diagram type's to say. -->
        <p
          v-else-if="!editing && selection.nodeElements.value.size > 0 && reader.offer.value"
          class="reader-hint"
          data-testid="reader-hint"
        >
          <strong>Reading</strong> Click an element to read the diagram from it: what it reaches and how
          far{{ reader.wholeFlow.offered.value ? ', with the flow along what it follows' : '' }}.
          {{ reader.offer.value.reach }}
          <label
            v-if="reader.wholeFlow.offered.value"
            class="reader-whole-flow"
          >
            <input
              type="checkbox"
              :checked="reader.wholeFlow.on.value"
              data-testid="reader-whole-flow"
              @change="reader.wholeFlow.toggle()"
            >
            Show flow on the whole diagram
          </label>
        </p>
        <p
          v-else-if="!editing && reader.offer.value === null"
          class="reader-hint"
          data-testid="reader-not-offered"
        >
          <strong>Reading</strong> Not offered for this diagram type: it draws nothing a reach could follow
          from a selection.
        </p>
      </template>
    </DiagramEntitySidebar>
  </FullscreenDock>
</template>

<style scoped>
.reader-hint {
  margin: 0;
  padding: 10px 12px;
  border-bottom: 1px solid var(--hair);
  font-size: 12px;
  color: var(--muted);
}
.reader-hint strong { display: block; margin-bottom: 2px; font-size: 12.5px; color: var(--ink); }
.reader-whole-flow {
  display: flex; align-items: center; gap: 6px; margin-top: 8px; color: var(--ink); cursor: pointer;
}
</style>
