<script setup lang="ts">
import { readAssuranceStatus } from '../composables/useAssuranceStatus'
import { isCleared } from './AssuranceStoreStatus.helpers'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { browseTarget } from './NavBar.helpers'
import { computed, inject, onMounted, ref } from 'vue'
import { Effect } from 'effect'
import { modelServiceKey } from '../keys'
import { searchHitRoute, searchHitTypeLabel } from '../lib/searchNavigation'
import ArchimateTypeGlyph from './ArchimateTypeGlyph.vue'
import SyncStatusCluster from './SyncStatusCluster.vue'
import EngagementSwitcher from './EngagementSwitcher.vue'
import PreferencesMenu from './PreferencesMenu.vue'
import PlanMenu from './PlanMenu.vue'
import AccountMenu from './AccountMenu.vue'
import { ADMINISTRATION_ADDRESSES } from '../router/accountAddresses'
import type { EnterpriseSyncStatus, SearchHit, SyncAuthority, UpstreamStanding } from '../../domain'
import { readErrorMessage } from '../lib/errors'

type SaveMode = 'engagement-save' | 'enterprise-save' | 'enterprise-submit' | 'enterprise-withdraw'

defineProps<{
  engDirty: boolean
  engUpstream: UpstreamStanding | null
  entStatus: EnterpriseSyncStatus | null
  authorityKnown: boolean
  authority: SyncAuthority | null
}>()

const emit = defineEmits<{ openSaveDialog: [mode: SaveMode] }>()

const svc = inject(modelServiceKey)!
const route = useRoute()
const router = useRouter()

// A viewpoint-driven execution surface (/entities?viewpoint=…, /graph?viewpoint=…)
// belongs to Viewpoints in the user's mental model — highlight follows the origin, not
// the host path.
const viewpointDriven = computed(() => Boolean(route.query.viewpoint))

const browseTo = computed(() => browseTarget(route.path, route.query))
// Administration is never mixed into modelling navigation, nor modelling into Administration: its
// pages keep only the brand, the engagement and the account control.
const administering = computed(() => route.path.startsWith(ADMINISTRATION_ADDRESSES.overview))

// The icon library is a tab of the diagram library, so Diagrams is the current section there too.
const iconsOpen = computed(() => route.path.startsWith('/icons'))

const searchQuery = ref('')
type SearchDropdownHit = SearchHit | {
  record_type: 'entity'
  artifact_id: string
  name: string
  artifact_type: string
}

/**
 * How many rows the dropdown shows, and therefore how many it asks for.
 *
 * The two have to be the same number. It asked for 20 and displayed the first 12, and the ranking
 * draws subordinate kinds last by design — so the scratchpad notes it reserved room for landed at
 * positions 19 and 20 and were sliced off every time, making a pad unfindable from the search box
 * however exactly its title matched. Asking for what will be shown is what lets the use case's own
 * reservation apply to the window a reader actually sees; the same mistake was fixed in
 * `/api/search`, which used to ask for three times its caller's limit and re-cut the result.
 */
const SEARCH_DROPDOWN_ROWS = 12

const searchHits = ref<SearchDropdownHit[]>([])
const showDropdown = ref(false)
let debounceTimer: ReturnType<typeof setTimeout> | null = null

const onSearchInput = () => {
  const q = searchQuery.value.trim()
  if (debounceTimer) clearTimeout(debounceTimer)
  if (q.length < 2) { searchHits.value = []; showDropdown.value = false; return }
  debounceTimer = setTimeout(() => {
    void Effect.runPromise(svc.search(q, SEARCH_DROPDOWN_ROWS))
      .then((result) => {
        const raw = result.items
        const seen = new Set<string>()
        const resolved: SearchDropdownHit[] = []
        for (const hit of raw) {
          if (hit.record_type !== 'connection' && !seen.has(hit.artifact_id)) {
            seen.add(hit.artifact_id)
            resolved.push(hit)
          }
        }
        const entityNames = new Map(resolved.map((hit) => [hit.artifact_id, hit.name]))
        searchHits.value = resolved.slice(0, SEARCH_DROPDOWN_ROWS).map((hit) => ({
          ...hit,
          name: entityNames.get(hit.artifact_id) ?? hit.artifact_id,
        }))
        showDropdown.value = searchHits.value.length > 0
      })
      .catch((error: unknown) => {
        console.error('Search failed', readErrorMessage(error))
        searchHits.value = []
        showDropdown.value = false
      })
  }, 280)
}

const selectHit = (hit: SearchDropdownHit) => {
  showDropdown.value = false; searchQuery.value = ''; searchHits.value = []
  const to = searchHitRoute(hit)
  if (to) void router.push(to)
}
const submitSearch = () => {
  const q = searchQuery.value.trim()
  if (!q) return
  showDropdown.value = false
  void router.push({ path: '/search', query: { q } })
  searchQuery.value = ''; searchHits.value = []
}
const onSearchBlur = () => { setTimeout(() => { showDropdown.value = false }, 180) }
const onSearchFocus = () => { if (searchHits.value.length > 0) showDropdown.value = true }
const hitGlyphType = (hit: SearchDropdownHit) =>
  (hit.record_type === 'diagram' || hit.record_type === 'connection') ? 'generic' : (hit.artifact_type ?? 'generic')


// The assurance link is offered to a reader cleared for the store; one who is not is never sent there.
const assuranceStatus = ref<'unlocked' | 'locked' | 'not_initialised' | null>(null)
onMounted(async () => {
  const status = await readAssuranceStatus()
  if (status !== null && isCleared(status)) assuranceStatus.value = status.status
})
</script>

<template>
  <header class="nav">
    <RouterLink
      class="nav__brand"
      to="/"
    >
      Architecture Repository
    </RouterLink>
    <EngagementSwitcher />
    <nav
      v-if="!administering"
      class="nav__links"
      aria-label="Primary"
    >
      <RouterLink
        :to="browseTo"
        :class="{ 'nav__link--suppressed': viewpointDriven }"
      >
        Browse
      </RouterLink>
      <RouterLink to="/documents">
        Documents
      </RouterLink>
      <RouterLink
        to="/diagrams"
        :class="{ 'nav__link--forced-active': iconsOpen }"
      >
        Diagrams
      </RouterLink>
      <PlanMenu />
      <RouterLink
        to="/viewpoints"
        :class="{ 'nav__link--forced-active': viewpointDriven }"
      >
        Viewpoints
      </RouterLink>
      <RouterLink
        v-if="assuranceStatus !== null"
        to="/assurance"
        :title="assuranceStatus === 'unlocked' ? 'Assurance store unlocked' : 'Assurance store locked'"
      >
        {{ assuranceStatus === 'unlocked' ? '🔓' : '🔒' }} Assurance
      </RouterLink>
    </nav>
    <div
      class="nav__workflow"
      role="group"
      aria-label="Workflow and status"
    >
      <SyncStatusCluster
        v-if="!administering"
        class="nav__status"
        :authority-known="authorityKnown"
        :authority="authority"
        :enterprise="entStatus"
        :engagement-dirty="engDirty"
        :engagement-upstream="engUpstream"
        @open-save-dialog="emit('openSaveDialog', $event)"
      />
      <form
        v-if="!administering"
        class="nav__search"
        @submit.prevent="submitSearch"
      >
        <input
          v-model="searchQuery"
          class="nav__search-input"
          type="search"
          placeholder="Search…"
          aria-label="Search"
          autocomplete="off"
          @input="onSearchInput"
          @focus="onSearchFocus"
          @blur="onSearchBlur"
        >
        <div
          v-if="showDropdown"
          class="nav__search-dropdown"
        >
          <button
            v-for="hit in searchHits"
            :key="hit.artifact_id"
            class="nav__search-item"
            @mousedown.prevent="selectHit(hit)"
          >
            <ArchimateTypeGlyph
              :type="hitGlyphType(hit)"
              :size="14"
              class="nav__search-item-glyph"
            />
            <span class="nav__search-item-name">{{ hit.name || hit.artifact_id }}</span>
            <span class="nav__search-item-type">{{ searchHitTypeLabel(hit) }}</span>
          </button>
        </div>
      </form>
      <PreferencesMenu />
      <AccountMenu />
    </div>
  </header>
</template>

<style scoped>
.nav { display: flex; align-items: center; gap: 20px; padding: 0 24px; height: 48px; background: var(--nav); color: var(--nav-text); position: sticky; top: 0; z-index: 10; }
.nav__brand { font-weight: 600; font-size: 15px; color: var(--nav-text); white-space: nowrap; flex-shrink: 0; }
.nav__brand:hover { text-decoration: none; color: #93c5fd; }
/* Shrink order: the search gives way first, then the status landmark; the primary links keep their
   size. It used to be the other way round, and what "the links truncate first" costs depends on
   how many there are: with one more destination in the bar, 1440px — the ordinary laptop width —
   cut "Viewpoints" mid-word and clipped Assurance out of the bar entirely, so a whole section had
   no way in. A status sentence losing its tail still reads; a destination that is not drawn is
   gone. The search before the status: an empty field narrower by a few characters loses nothing,
   and with the engagement switcher and the account control in the bar the status shrank first and
   read "Enterprise up t…" at 1440px. Flex shrinks every item at once, weighted, so the status's
   weight is a ten-thousandth rather than zero: below a layout unit while the search can still give, and the
   status still yields once the search is at its floor. */
.nav__links { display: flex; gap: 4px; flex-wrap: nowrap; flex-shrink: 0; }
.nav__links a { color: var(--nav-link); font-size: 13px; padding: 4px 8px; border-radius: 4px; white-space: nowrap; }
.nav__links a.router-link-active { color: var(--nav-text); font-weight: 500; background: var(--nav-active); }
.nav__links a:hover { color: var(--nav-text); text-decoration: none; background: var(--nav-hover); }
.nav__links a.nav__link--suppressed.router-link-active {
  color: var(--nav-link); font-weight: 400; background: transparent; }
.nav__links a.nav__link--forced-active { color: var(--nav-text); font-weight: 500; background: var(--nav-active); }
.nav__workflow { margin-inline-start: auto; display: flex; align-items: center; gap: 12px; min-width: 0; }
.nav__status { flex-shrink: 0.0001; }
.nav__search { display: flex; align-items: center; min-width: 0; position: relative; }
.nav__search-input { width: clamp(140px, 18vw, 260px); min-width: 88px; max-width: 100%; padding: 5px 10px; border-radius: 5px; border: 1px solid var(--nav-field-border); background: var(--nav-field); color: var(--nav-text); font-size: 13px; outline: none; transition: width .2s, border-color .15s; }
.nav__search-input::placeholder { color: var(--nav-link); }
.nav__search-input:focus { width: clamp(180px, 22vw, 340px); border-color: var(--nav-link); background: var(--nav); }
.nav__search-input::-webkit-search-cancel-button { display: none; }
.nav__search-dropdown { position: absolute; top: calc(100% + 4px); right: 0; width: 100%; min-width: 0; background: var(--surface); border: 1px solid var(--border); border-radius: 6px; box-shadow: 0 8px 24px rgba(0,0,0,.18); max-height: 320px; overflow-y: auto; z-index: 100; }
.nav__search-item { display: flex; align-items: flex-start; gap: 7px; width: 100%; padding: 8px 12px; border: none; background: none; cursor: pointer; text-align: left; font-size: 13px; color: var(--text); }
.nav__search-item:hover { background: var(--soft); }
.nav__search-item-glyph { flex-shrink: 0; color: var(--muted); margin-top: 1px; }
.nav__search-item-name { flex: 1; font-weight: 500; }
.nav__search-item-type { font-size: 11px; color: var(--muted); white-space: nowrap; flex-shrink: 0; }
@media (max-width: 1060px) {
  .nav { gap: 12px; padding: 0 16px; }
  /* Past this width the search gives up its floor rather than push a destination off the bar. */
  .nav__search-input { min-width: 0; }
}
@media (max-width: 820px) {
  .nav__brand { font-size: 13px; }
  .nav__search-input { width: clamp(80px, 12vw, 160px) !important; }
}
</style>
