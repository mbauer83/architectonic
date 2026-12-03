<script setup lang="ts">
import { apiUrl } from '../../adapters/http/apiAddress'
import { computed, inject, onMounted, onUnmounted, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import type { EntityList, EntityTaxonomy, GroupList, ModuleSummary } from '../../domain'
import type { RepoScope, RepoError } from '../../ports/ModelRepository'
import { modelServiceKey } from '../keys'
import { useQuery } from '../composables/useQuery'
import { usePagination } from '../composables/usePagination'
import { useTierFacet } from '../composables/useTierFacet'
import {
  LIST_TIERS,
  tierAllowsEngagementCollections,
  withTier,
  type TierSelection,
} from '../lib/tierUrlState'
import { entityListScope, groupFromQuery, savedGroupToMerge } from '../composables/listRequestParams'
import { createRouteInside } from '../router/artifactRoutes'
import ArtifactBadges from '../components/ArtifactBadges.vue'
import TierFacet from '../components/TierFacet.vue'
import EntitiesTreemap from '../components/EntitiesTreemap.vue'
import ArchimateTypeGlyph from '../components/ArchimateTypeGlyph.vue'
import SpecializationBadges from '../components/SpecializationBadges.vue'
import EntityGroupNavTree from '../components/EntityGroupNavTree.vue'
import ViewpointTablePage from '../components/ViewpointTablePage.vue'
import DataTable from '../components/DataTable.vue'
import type { DataTableColumn, SortDirection } from '../components/DataTable.types'
import { domainStyle, friendlyEntityId, getDomainLabel, getEntityConnectionTotal } from '../lib/domains'
import { formatLastModified, lastModifiedTitle } from '../lib/lastModified'
import { entityCreateRoute, entityDetailRoute, filtersToEntityCriteriaMapping, isServerSortKey, sortEntityRows } from './EntitiesView.helpers'
import { STORAGE_KEYS } from '../lib/applicationStorage'

type ViewMode = 'table' | 'treemap'

const PAGE_SIZE = 50
const STORAGE_KEY = STORAGE_KEYS.groupModelProject

const svc = inject(modelServiceKey)!
const route = useRoute()
const router = useRouter()
const entityListState = useQuery<EntityList, RepoError>()
const groupsState = useQuery<GroupList, RepoError>()
const taxonomyState = useQuery<EntityTaxonomy, RepoError>()
const modulesState = useQuery<readonly ModuleSummary[], RepoError>()

const { tier } = useTierFacet(LIST_TIERS)
const isGlobal = computed(() => tier.value === 'enterprise')

const activeDomain = computed(() => (route.query.domain as string | undefined) ?? '')
// `?group=all` resolves to "every collection", the same as an absent parameter — but the two mean
// different things to the saved-preference merge in `onMounted`, which reads the raw value for that.
const activeGroup = computed(() => groupFromQuery(route.query.group as string | undefined))
const viewMode = computed<ViewMode>(() => route.query.view === 'treemap' ? 'treemap' : 'table')
const typeFilter = ref((route.query.type as string | undefined) ?? '')
const sortKey = ref<string | null>(null)
const sortDir = ref<SortDirection>('asc')
const showArchivedGroups = ref(false)

// Group view: any selected group, including the real empty "uncategorized" group.
// All group entities are loaded at once (every page walked); domain/type filters are client-side.
// Non-group view: server-side domain+type filtering with PAGE_SIZE pagination.
const isGroupView = computed(() =>
  !isGlobal.value && Boolean(activeGroup.value)
)
const listScope = computed<RepoScope | undefined>(() => entityListScope(tier.value, isGroupView.value))

const { currentPage, pageCount, hasPrev, hasNext, goNext, goPrev, reset: resetPage, cursor, arrived } =
  usePagination(computed(() => entityListState.data.value?.total ?? 0), PAGE_SIZE)
// The page offers the cursor onward; the group view, which reads every page at once, offers none.
watch(() => entityListState.data.value, (page) => arrived(page?.next_cursor))

const replaceQuery = (patch: Record<string, string | undefined>) =>
  void router.replace({ query: { ...route.query, ...patch }, hash: route.hash })

const selectTier = (value: TierSelection) => {
  const query = withTier(route.query, value)
  if (!tierAllowsEngagementCollections(value)) delete query.group
  void router.replace({ query, hash: route.hash })
}

const setDomain = (domain: string) => replaceQuery({ domain: domain || undefined })
const setGroup = (group: string) => {
  replaceQuery({ group: group || undefined, domain: undefined })
  localStorage.setItem(STORAGE_KEY, group)
}
const goToGroups = () => { localStorage.removeItem(STORAGE_KEY); void router.push('/entities/groups') }
const setViewMode = (view: ViewMode) => replaceQuery({ view: view === 'table' ? undefined : view })

const saveFiltersAsViewpoint = () => {
  const mapping = filtersToEntityCriteriaMapping(activeDomain.value, typeFilter.value)
  void router.push({ path: '/viewpoints', query: { seedEntityCriteria: JSON.stringify(mapping) } })
}

// A native-field order is resolved by the server over the whole filtered population; ordering the
// 50 rows of one page client-side would read as if it had ordered all of them.
const serverOrder = computed(() => isServerSortKey(sortKey.value)
  ? { sort: sortKey.value ?? undefined, order: sortDir.value }
  : {})

// The order the currently-loaded rows were fetched with, so a sort change can tell whether it
// needs the server at all.
const loadedOrder = ref('')
const orderKey = () => `${serverOrder.value.sort ?? ''}:${serverOrder.value.order ?? ''}`

const loadCurrentPage = () => {
  loadedOrder.value = orderKey()
  return entityListState.run(
    isGroupView.value
      ? svc.listEveryEntity({ scope: listScope.value, group: activeGroup.value, ...serverOrder.value })
      : svc.listEntities({
          scope: listScope.value,
          domain: activeDomain.value || undefined,
          artifactType: typeFilter.value || undefined,
          limit: PAGE_SIZE,
          cursor: cursor.value,
          ...serverOrder.value,
        }),
  )
}

const load = () => { resetPage(); loadCurrentPage() }
const loadGroups = () => groupsState.run(svc.listGroups('model-project'))
const loadModules = () => modulesState.run(svc.listModules())
const loadTaxonomy = () => taxonomyState.run(
  svc.listEntityTaxonomy({ scope: listScope.value, group: activeGroup.value || undefined })
)

const goToNextPage = () => { goNext(); loadCurrentPage() }
const goToPrevPage = () => { goPrev(); loadCurrentPage() }

// ── Viewpoint-driven table execution ────────────────────────────────────────
// A `?viewpoint=` query switches this catalog view to ViewpointTablePage — the same
// table driven by a fixed viewpoint population instead of domain/group browsing.
const viewpointSlug = computed(() => (route.query.viewpoint as string | undefined) ?? null)

onMounted(() => {
  if (viewpointSlug.value) return
  // The *raw* `?group=`, not `activeGroup`: an absent parameter restores the last collection browsed
  // and an explicit `all` does not, though both resolve to the same empty selection.
  const saved = savedGroupToMerge(route.query.group as string | undefined, tier.value, localStorage.getItem(STORAGE_KEY))
  if (saved) {
    void router.replace({ query: { ...route.query, group: saved }, hash: route.hash })
  }
  load()
  loadGroups()
  loadModules()
  loadTaxonomy()
})

watch(tier, () => { typeFilter.value = ''; loadTaxonomy(); load() })
watch(activeGroup, () => { loadTaxonomy(); load() })
watch(activeDomain, () => { typeFilter.value = '' })
watch([activeDomain, typeFilter], () => { if (!isGroupView.value) load() })

let refreshEventSource: EventSource | null = null
onMounted(() => {
  refreshEventSource = new EventSource(apiUrl('/api/events'))
  refreshEventSource.addEventListener('artifact_write_completed', () => { load(); loadGroups(); loadTaxonomy() })
})
onUnmounted(() => { refreshEventSource?.close() })

const groupOptions = computed(() => {
  // Counts come from the registry's whole-catalog member_count — deriving them from the loaded
  // (group-filtered, paginated) list made every non-active group read zero until clicked.
  const registryData = groupsState.data.value?.['model-projects']
  if (!registryData) return []
  const result = registryData.map(g => ({
    slug: g.slug,
    name: g.name,
    count: g.member_count ?? 0,
    archived: g.archived ?? false,
    meta_ontology: g.meta_ontology ?? '',
  }))
  return [...result].sort((a, b) => {
    if (a.archived !== b.archived) return a.archived ? 1 : -1
    if (a.slug === 'uncategorized' && b.slug !== 'uncategorized') return 1
    if (b.slug === 'uncategorized' && a.slug !== 'uncategorized') return -1
    return a.name.localeCompare(b.name)
  })
})

const activeDomainCounts = computed((): Record<string, number> | undefined => {
  const tax = taxonomyState.data.value
  if (!tax) return undefined
  return Object.fromEntries(tax.domains.map(d => [d.name, d.count]))
})

const uniqueTypes = computed(() => {
  const tax = taxonomyState.data.value
  if (tax) {
    const domains = activeDomain.value ? tax.domains.filter(d => d.name === activeDomain.value) : tax.domains
    return [...new Set(domains.flatMap(d => d.types.map(t => t.name)))].sort()
  }
  return [...new Set((entityListState.data.value?.items ?? []).map(e => e.artifact_type))].sort()
})

// A re-ordered population has a different first page, so any change to the *server-resolved*
// order refetches from page one — including dropping it, so that paging afterwards is consistent
// with what is on screen. Switching between page-scoped columns needs no request at all.
const applySort = () => { if (orderKey() !== loadedOrder.value) load() }

const columns = computed<DataTableColumn[]>(() => [
  { key: 'name', label: 'Name', sortable: true },
  { key: 'artifact_type', label: 'Type', sortable: true },
  ...(activeDomain.value ? [] : [{ key: 'domain', label: 'Domain', sortable: true }]),
  {
    key: 'total',
    label: 'Connections',
    sortable: true,
    minWidth: '170px',
    note: isGroupView.value ? undefined : 'this page only',
    subColumns: [{ key: 'in', label: 'in' }, { key: 'sym', label: 'sym' }, { key: 'out', label: 'out' }],
  },
  { key: 'last_updated', label: 'Last modified', sortable: true },
  { key: 'status', label: 'Status', sortable: true },
])

const sortedEntities = computed(() => {
  // Group view: server returns all group items, client filters by domain + type.
  // Non-group view: server already filtered; client only re-ranks page-scoped columns.
  const items = isGroupView.value
    ? (entityListState.data.value?.items.filter(item =>
        (!typeFilter.value || item.artifact_type === typeFilter.value) &&
        (!activeDomain.value || item.domain === activeDomain.value)
      ) ?? [])
    : (entityListState.data.value?.items ?? [])
  return sortEntityRows(items, sortKey.value, sortDir.value === 'asc' ? 1 : -1)
})

const browseReturnQuery = computed(() => {
  const q: Record<string, string> = {}
  if (activeDomain.value) q.domain = activeDomain.value
  if (viewMode.value !== 'table') q.view = viewMode.value
  if (typeFilter.value) q.type = typeFilter.value
  return q
})

const pageTitle = computed(() => {
  const scope = isGlobal.value ? 'Enterprise ' : ''
  const domainPart = activeDomain.value ? `${getDomainLabel(activeDomain.value)} ` : ''
  return `${scope}${domainPart}Entities`
})
const displayCount = computed(() => {
  const total = entityListState.data.value?.total ?? 0
  if (isGroupView.value && (activeDomain.value || typeFilter.value)) return `${sortedEntities.value.length} / ${total}`
  return String(total)
})
</script>

<template>
  <ViewpointTablePage
    v-if="viewpointSlug"
    :slug="viewpointSlug"
  />
  <div
    v-else
    class="layout"
  >
    <aside
      v-if="!isGlobal"
      class="sidebar"
    >
      <div class="sidebar-header">
        <h2 class="sidebar-title">
          Project
        </h2>
        <RouterLink
          to="/entities/groups"
          class="manage-link"
          title="Manage projects"
        >
          ⚙
        </RouterLink>
      </div>

      <EntityGroupNavTree
        :groups="groupOptions"
        :active-group="activeGroup"
        :active-domain="activeDomain"
        :manageable="true"
        :show-archived="showArchivedGroups"
        :domain-counts="activeDomainCounts"
        :modules="modulesState.data.value ?? undefined"
        axis="model-project"
        @update:active-group="setGroup"
        @update:active-domain="setDomain"
        @update:show-archived="v => showArchivedGroups = v"
        @group-mutated="() => { load(); loadGroups(); loadTaxonomy() }"
        @navigate-to-groups="goToGroups"
      />
    </aside>

    <section class="content">
      <div class="content-header">
        <div>
          <h1 class="page-title">
            <span
              v-if="isGlobal"
              class="global-badge"
            >Enterprise</span>
            {{ pageTitle }}
            <span
              v-if="entityListState.data.value"
              class="count"
            >({{ displayCount }})</span>
          </h1>
          <p class="subtitle">
            <template v-if="isGlobal">
              Read-only view of the shared enterprise repository.
            </template>
            <template v-else>
              Filter by project and domain, then inspect the catalog as a sortable table or treemap.
            </template>
          </p>
        </div>
        <div class="actions">
          <TierFacet
            :model-value="tier"
            :allowed="LIST_TIERS"
            @update:model-value="selectTier"
          />
          <div class="view-toggle">
            <button
              class="toggle-btn"
              :class="{ 'toggle-btn--active': viewMode === 'table' }"
              @click="setViewMode('table')"
            >
              Table
            </button>
            <button
              class="toggle-btn"
              :class="{ 'toggle-btn--active': viewMode === 'treemap' }"
              @click="setViewMode('treemap')"
            >
              Treemap
            </button>
          </div>
          <RouterLink
            v-if="!isGlobal"
            :to="createRouteInside(entityCreateRoute(), activeGroup)"
            class="create-btn"
          >
            + Create Entity
          </RouterLink>
          <RouterLink
            v-if="!isGlobal"
            to="/model/wizard"
            class="wizard-link"
            title="Guided modeling — questionnaires that walk you from motivation to application"
          >
            ✨ Guided
          </RouterLink>
        </div>
      </div>

      <div class="toolbar">
        <label class="toolbar-field">
          <span>Type</span>
          <select
            v-model="typeFilter"
            class="toolbar-select"
          >
            <option value="">All</option>
            <option
              v-for="type in uniqueTypes"
              :key="type"
              :value="type"
            >{{ type }}</option>
          </select>
        </label>
        <button
          v-if="!isGlobal"
          type="button"
          class="save-as-viewpoint-btn"
          title="Turn the current domain/type filters into a reusable viewpoint definition"
          @click="saveFiltersAsViewpoint"
        >
          💾 Save as viewpoint…
        </button>
      </div>

      <div
        v-if="entityListState.loading.value"
        class="state-msg"
      >
        Loading…
      </div>
      <div
        v-else-if="entityListState.errorMessage.value"
        class="state-msg state-msg--error"
      >
        {{ entityListState.errorMessage.value }}
      </div>

      <template v-else-if="entityListState.data.value">
        <div
          v-if="sortedEntities.length === 0"
          class="state-msg"
        >
          <template v-if="activeGroup">
            No entities in "{{ groupOptions.find(g => g.slug === activeGroup)?.name ?? activeGroup }}" yet.
          </template>
          <template v-else>
            No entities found{{ activeDomain ? ` in ${getDomainLabel(activeDomain)}` : '' }}{{ typeFilter ? ` of type "${typeFilter}"` : '' }}.
          </template>
        </div>

        <EntitiesTreemap
          v-else-if="viewMode === 'treemap'"
          :items="sortedEntities"
          :active-domain="activeDomain"
        />

        <template v-else>
          <div class="table-card">
            <DataTable
              v-model:sort-key="sortKey"
              v-model:sort-dir="sortDir"
              :columns="columns"
              :rows="sortedEntities"
              row-key="artifact_id"
              :row-class="entity => entity.is_global ? 'row--global' : undefined"
              @sort="applySort"
            >
              <template #name="{ row: entity }">
                <RouterLink :to="{ path: entityDetailRoute(entity.artifact_id), query: browseReturnQuery }">
                  {{ entity.name || friendlyEntityId(entity.artifact_id) }}
                </RouterLink>
                <ArtifactBadges
                  :is-global="entity.is_global"
                  :standing="entity.baseline_standing"
                  :suppress-tier="isGlobal"
                />
                <button
                  v-if="!activeGroup && groupOptions.length > 1 && entity.group && entity.group !== 'uncategorized'"
                  class="group-chip"
                  :title="`In group: ${entity.group}`"
                  @click="setGroup(entity.group ?? '')"
                >
                  {{ entity.group }}
                </button>
              </template>

              <template #artifact_type="{ row: entity }">
                <span class="type-cell">
                  <ArchimateTypeGlyph
                    :type="entity.artifact_type"
                    :size="15"
                    class="type-glyph"
                  />
                  <span class="mono">{{ entity.artifact_type }}</span>
                  <SpecializationBadges :specializations="entity.specializations" />
                </span>
              </template>

              <template #domain="{ row: entity }">
                <span
                  class="domain-badge domain-fill"
                  :style="domainStyle(entity.domain)"
                >{{ entity.domain }}</span>
              </template>

              <template #total="{ row: entity }">
                <span class="conn-counts">{{ getEntityConnectionTotal(entity) }}<span class="conn-split">({{ entity.conn_in ?? 0 }} / {{ entity.conn_sym ?? 0 }} / {{ entity.conn_out ?? 0 }})</span></span>
              </template>

              <template #last_updated="{ row: entity }">
                <span
                  class="stamp"
                  :title="lastModifiedTitle(entity.last_updated)"
                >{{ formatLastModified(entity.last_updated) }}</span>
              </template>

              <template #status="{ row: entity }">
                <span
                  class="status-badge"
                  :class="`status--${entity.status}`"
                >{{ entity.status }}</span>
              </template>
            </DataTable>
          </div>

          <div
            v-if="!isGroupView && pageCount > 1"
            class="pagination"
          >
            <button
              class="page-btn"
              :disabled="!hasPrev"
              @click="goToPrevPage"
            >
              ← Prev
            </button>
            <span class="page-info">Page {{ currentPage + 1 }} of {{ pageCount }}</span>
            <button
              class="page-btn"
              :disabled="!hasNext"
              @click="goToNextPage"
            >
              Next →
            </button>
          </div>
        </template>
      </template>
    </section>
  </div>
</template>

<style scoped src="./EntitiesView.css"></style>
