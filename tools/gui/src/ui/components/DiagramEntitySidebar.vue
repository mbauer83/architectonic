<script setup lang="ts">
import { entityDetailRoute, entityGraphRoute } from '../router/artifactRoutes'
/**
 * Diagram detail's right-hand sidebar: entity list plus whichever detail panel is active
 * (a viewer-extension sub-part, a selected connection with its inline edge-label editor, or
 * a selected entity). All selection *state* is owned by `useDiagramSvgSelection` in the
 * parent view — this component only renders it and emits the click/edit intents back up.
 */
import { computed, ref } from 'vue'
import type { DiagramConnection, RenderedEntityDetail, DiagramContextEntity } from '../../domain'
import type { DiagramViewerExtension } from '../lib/diagramViewerExtensions'
import type { QueryHandle } from '../composables/useQuery'
import type { RepoError } from '../../ports/ModelRepository'
import type { NotFoundError } from '../../domain'
import type { MarkdownError } from '../../application/MarkdownService'
import type { WitnessChainDisplay } from '../composables/useWitnessChain'
import { domainStyle, getDomainColor } from '../lib/domains'
import { toGlyphKey } from '../lib/glyphKey'
import { RELATION_WORDS } from '../lib/readingWords'
import { connectionTypeLabel } from '../../domain/connectionTypeLabel'
import RelationLineFacts from './RelationLineFacts.vue'
import { isDiagramOnly } from '../views/DiagramDetailView.helpers'
import { contentHtmlWithoutTitleHeading } from './entityContentHtml'
import ArchimateTypeGlyph from './ArchimateTypeGlyph.vue'
import ElementCorrespondenceList from './ElementCorrespondenceList.vue'
import SidebarEntityEditor from './SidebarEntityEditor.vue'

const props = defineProps<{
  entities: readonly DiagramContextEntity[]
  viewerExtension: DiagramViewerExtension | undefined
  selectedId: string | null
  selectedConnection: DiagramConnection | null
  selectedSubPart: unknown
  /** Raw diagram-entities record for the selected entity — the authoritative source a diagram
   * type's `entityDetailSection` reads its own fields from (complete, unlike `RenderedEntityDetail.extra`). */
  selectedEntityRecord?: Record<string, unknown> | null
  /** Editable-metadata config per diagram-only entity type (the single source of truth); forwarded
   * opaquely to the diagram type's detail components, which resolve their own type. */
  editableMetadataByType?: Record<string, unknown> | null
  /** Bumped on every selection change — keys the detail editors so a new selection re-mounts them
   * in read-only view, never stuck in the prior element's edit form. */
  selectionToken?: number
  entityQuery: QueryHandle<RenderedEntityDetail, RepoError | NotFoundError | MarkdownError>
  edgeLabelInput: string
  edgeLabelError: string | null
  /** A failed sidebar metadata edit (classifier or attribute) — surfaced so the operator sees
   * the write did not land and their edited values are preserved for retry. */
  metadataError?: string | null
  /** Set only when `selectedConnection` is a derived (composed) relationship — a real
   * modeled connection has no witness chain to show. */
  witnessChain?: WitnessChainDisplay | null
  /** Whether the entity list steps aside for what the `lead` slot shows, as the Reading panel does. */
  listFolded?: boolean
}>()
const emit = defineEmits<{
  'select-entity': [id: string]
  /** A row of the list chosen, by a click or by Enter in the find field. */
  find: [id: string]
  'clear-connection': []
  'clear-sub-part': []
  'update:edgeLabelInput': [value: string]
  'save-edge-label': []
  'sub-part-save': [payload: { classifierId: string; attributeId: string; patch: Record<string, unknown> }]
  'entity-meta-save': [payload: { classifierId: string; patch: Record<string, unknown> }]
  'entity-edited': []
}>()

/** Find on this diagram (owner, Q21): the list narrowed to the names that contain what is typed. */
const filter = ref('')
const listed = computed(() => {
  const wanted = filter.value.trim().toLowerCase()
  return wanted ? props.entities.filter((entity) => entity.name.toLowerCase().includes(wanted)) : props.entities
})
const chooseFirst = () => { if (listed.value[0]) emit('find', listed.value[0].artifact_id) }
/** Escape clears the text first and keeps the key (Q40); the selection waits for the next press. */
const clearFilter = (event: KeyboardEvent) => {
  if (!filter.value) return
  event.stopPropagation()
  filter.value = ''
}

/**
 * What the selected element says it corresponds to in the model.
 *
 * Read from the diagram's own rows rather than from the entity read: a correspondence belongs to the
 * *diagram*, and the same element drawn on two diagrams may represent two different things. The
 * entity read has no diagram in hand and could only ever answer for one of them.
 */
const selectedBindings = computed(() => {
  const row = props.entities.find((entity) => entity.artifact_id === props.selectedId)
  return row?.bindings ?? []
})

// Strips a first-heading duplicate of the entity's own name — the raw markdown-rendered content
// otherwise repeats the title the panel already shows above it.
const selectedEntityDetailHtml = computed(() => {
  const entity = props.entityQuery.data.value
  if (!entity) return null
  return contentHtmlWithoutTitleHeading(entity.content_html, entity.name)
})

/** A diagram-only entity (classifier, C4-derived node) has no standalone file, so the entity
 * page it would link to is undefined — render its name as static text, not a link. */
const selectedIsDiagramOnly = computed(() => {
  const entity = props.entityQuery.data.value
  return entity ? isDiagramOnly(entity) : false
})
</script>

<template>
  <aside class="sidebar card">
    <slot name="lead" />
    <div
      v-if="!listFolded"
      class="sb-hdr"
    >
      <span class="sb-title">Entities</span>
      <span class="sb-count">{{ filter ? `${listed.length} of ` : '' }}{{ entities.length }}</span>
    </div>
    <div
      v-if="!listFolded"
      class="sb-search"
    >
      <input
        v-model="filter"
        type="search"
        placeholder="Find on this diagram…"
        aria-label="Find an element on this diagram"
        data-testid="diagram-find"
        @keydown.enter.prevent="chooseFirst"
        @keydown.esc="clearFilter"
      >
    </div>
    <ul
      v-if="!listFolded"
      class="ent-list"
    >
      <li
        v-for="e in listed"
        :key="e.artifact_id"
        class="ent-item"
        :class="{ 'ent--active': selectedId === e.artifact_id }"
        @click="emit('find', e.artifact_id)"
      >
        <span
          class="ent-glyph"
          :title="e.artifact_type"
        >
          <ArchimateTypeGlyph
            :type="toGlyphKey(e.artifact_type)"
            :size="13"
          />
        </span>
        <span
          class="ent-dot"
          :style="{ background: getDomainColor(e.domain) }"
        />
        <span class="ent-name">{{ e.name }}</span>
      </li>
    </ul>

    <component
      :is="viewerExtension.detailComponent"
      v-if="selectedSubPart && viewerExtension"
      :key="selectionToken"
      :detail="selectedSubPart"
      :editable-metadata-by-type="editableMetadataByType"
      @close="emit('clear-sub-part')"
      @save="emit('sub-part-save', $event)"
    />

    <div
      v-if="selectedConnection"
      class="ent-det"
    >
      <div class="det-hdr">
        <span class="det-name">{{ connectionTypeLabel(selectedConnection.conn_type) }}</span>
        <button
          class="det-close"
          @click="emit('clear-connection')"
        >
          ×
        </button>
      </div>
      <div class="conn-flow">
        {{ RELATION_WORDS.ends(selectedConnection.source_name, selectedConnection.target_name) }}
      </div>
      <div
        v-if="selectedConnection.certainty"
        class="det-derived"
      >
        <span
          class="chip"
          :class="`certainty--${selectedConnection.certainty}`"
        >{{ selectedConnection.certainty }} · derived, {{ selectedConnection.hops }} hop{{ selectedConnection.hops === 1 ? '' : 's' }}</span>
        <div
          v-if="witnessChain?.loading"
          class="chain-state-msg"
        >
          Loading witness chain…
        </div>
        <template v-else-if="witnessChain">
          <p class="chain-prose">
            <template
              v-for="(segment, index) in witnessChain.segments"
              :key="index"
            >
              <RouterLink
                v-if="segment.entityId"
                :to="entityDetailRoute(segment.entityId)"
                class="chain-entity"
              >
                {{ segment.text }}
              </RouterLink>
              <span
                v-else
                class="chain-arrow"
              >{{ segment.text }}</span>
            </template>
          </p>
          <p
            v-if="witnessChain.broken"
            class="chain-broken"
          >
            This witness chain no longer fully resolves — part of it may have changed since it was derived.
          </p>
        </template>
      </div>
      <div
        v-if="selectedConnection.content_text?.trim()"
        class="det-content"
      >
        {{ selectedConnection.content_text }}
      </div>
      <RelationLineFacts :relation="selectedConnection" />
      <div
        v-if="selectedConnection.edge_key"
        class="det-edge-label"
      >
        <label class="det-label-text">{{ RELATION_WORDS.label }}</label>
        <input
          :value="edgeLabelInput"
          class="det-label-input"
          placeholder="(derived)"
          @input="emit('update:edgeLabelInput', ($event.target as HTMLInputElement).value)"
          @keydown.enter.prevent="emit('save-edge-label')"
          @blur="emit('save-edge-label')"
        >
        <div
          v-if="edgeLabelError"
          class="det-label-err"
        >
          {{ edgeLabelError }}
        </div>
      </div>
    </div>
    <div
      v-if="selectedId && entityQuery.loading.value"
      class="ent-det ent-det--loading"
    >
      Loading…
    </div>
    <div
      v-if="entityQuery.data.value"
      class="ent-det"
    >
      <div class="det-hdr">
        <RouterLink
          v-if="!selectedIsDiagramOnly"
          :to="entityDetailRoute(entityQuery.data.value.artifact_id)"
          class="det-name"
        >
          {{ entityQuery.data.value.name }}
        </RouterLink>
        <span
          v-else
          class="det-name det-name--static"
        >
          {{ entityQuery.data.value.name }}
        </span>
        <button
          class="det-close"
          @click="emit('select-entity', selectedId!)"
        >
          ×
        </button>
      </div>
      <div class="det-chips">
        <span
          class="standing-chip domain-fill"
          :style="domainStyle(entityQuery.data.value.domain)"
        >{{ entityQuery.data.value.domain }}</span>
        <span
          class="standing-chip"
          :class="`status--${entityQuery.data.value.status}`"
        >{{ entityQuery.data.value.status }}</span>
        <span class="standing-chip chip-type">{{ entityQuery.data.value.artifact_type }}</span>
      </div>
      <ElementCorrespondenceList :bindings="selectedBindings" />
      <!-- Diagram-type-specific metadata section for a diagram-only entity (e.g. a datatype
           classifier): shown once, edited in place — never duplicated as a read-only block. -->
      <component
        :is="viewerExtension.entityDetailSection"
        v-if="viewerExtension?.entityDetailSection && selectedIsDiagramOnly && selectedId"
        :key="selectionToken"
        :entity="entityQuery.data.value"
        :entity-id="selectedId"
        :record="selectedEntityRecord ?? null"
        :editable-metadata-by-type="editableMetadataByType"
        @save="emit('entity-meta-save', $event)"
      />
      <!-- File-backed model entity: rendered content, with in-place editing of summary, status,
           and profile attributes (name/specialization/existence/connections stay structural). -->
      <SidebarEntityEditor
        v-else-if="!selectedIsDiagramOnly"
        :key="selectionToken"
        :entity="entityQuery.data.value"
        :content-html="selectedEntityDetailHtml"
        @saved="emit('entity-edited')"
      />
      <!-- Diagram-only entity without a type-specific section (e.g. C4-derived): read-only. -->
      <div
        v-else-if="selectedEntityDetailHtml"
        class="det-content markdown-body"
        v-html="selectedEntityDetailHtml"
      />
      <RouterLink
        :to="entityGraphRoute(entityQuery.data.value.artifact_id)"
        class="explore-lnk"
      >
        Explore in graph →
      </RouterLink>
    </div>

    <div
      v-if="metadataError"
      class="meta-err"
    >
      {{ metadataError }}
    </div>
  </aside>
</template>

<style scoped src="./DiagramEntitySidebar.css"></style>
