<script setup lang="ts">
import { computed, inject } from 'vue'
import ArtifactBadges from '../components/ArtifactBadges.vue'
import { RouterLink, useRouter } from 'vue-router'
import { modelServiceKey } from '../keys'
import { stressAnalysisStartRoute } from '../router/artifactRoutes'
import { LIST_TIERS } from '../lib/tierUrlState'
import { useDocumentsListState } from '../composables/useDocumentsListState'
import GroupSelector from '../components/GroupSelector.vue'
import TierFacet from '../components/TierFacet.vue'

const svc = inject(modelServiceKey)!
const router = useRouter()

const {
  tier, selectTier, collectionsAvailable,
  documentTypes, loading, error,
  docTypeFilter, titleFilter, showArchivedGroups,
  activeGroup, setGroup, goToGroups,
  groupOptions, filteredItems, load, loadGroups,
} = useDocumentsListState(svc)
const activeGroupName = computed(
  () => groupOptions.value.find((g) => g.slug === activeGroup.value)?.name ?? activeGroup.value,
)
</script>

<template>
  <div class="documents-page">
    <div class="layout">
      <aside
        v-if="collectionsAvailable"
        class="sidebar"
      >
        <div class="sidebar-header">
          <h2 class="sidebar-title">
            Collection
          </h2>
          <RouterLink
            to="/documents/groups"
            class="manage-link"
            title="Manage collections"
          >
            ⚙
          </RouterLink>
        </div>
        <GroupSelector
          :groups="groupOptions"
          :model-value="activeGroup"
          :show-archived="showArchivedGroups"
          :manageable="true"
          axis="document-collection"
          @update:model-value="setGroup"
          @update:show-archived="v => showArchivedGroups = v"
          @group-mutated="() => { load(); loadGroups() }"
          @navigate-to-groups="goToGroups"
        />
      </aside>
      <section class="content">
        <div class="page-header">
          <div>
            <h1 class="page-title">
              Documents
            </h1>
          </div>
          <div class="create-actions">
            <RouterLink
              class="create-btn create-btn--secondary"
              :to="stressAnalysisStartRoute()"
            >
              + New stress analysis
            </RouterLink>
            <button
              class="create-btn"
              type="button"
              @click="router.push('/documents/new')"
            >
              + New Document
            </button>
          </div>
        </div>

        <div class="toolbar card">
          <label class="toolbar-field">
            <span>Tier</span>
            <TierFacet
              :model-value="tier"
              :allowed="LIST_TIERS"
              @update:model-value="selectTier"
            />
          </label>
          <label class="toolbar-field">
            <span>Type</span>
            <select
              v-model="docTypeFilter"
              class="toolbar-select"
            >
              <option value="">All</option>
              <option
                v-for="type in documentTypes"
                :key="type.doc_type"
                :value="type.doc_type"
              >{{ type.name }}</option>
            </select>
          </label>
          <label class="toolbar-field toolbar-field--grow">
            <span>Title</span>
            <input
              v-model="titleFilter"
              class="toolbar-input"
              type="text"
              placeholder="Filter by title..."
            >
          </label>
        </div>

        <div
          v-if="loading"
          class="state-msg"
        >
          Loading…
        </div>
        <div
          v-else-if="error"
          class="state-msg state-msg--error"
        >
          {{ error }}
        </div>

        <div
          v-else
          class="card table-card"
        >
          <div class="result-count">
            {{ filteredItems.length }} document{{ filteredItems.length === 1 ? '' : 's' }}
          </div>
          <table class="documents-table">
            <thead>
              <tr>
                <th>Title</th>
                <th>Type</th>
                <th>Tier</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="doc in filteredItems"
                :key="doc.artifact_id"
              >
                <td>
                  <RouterLink :to="`/documents/${doc.artifact_id}`">
                    {{ doc.title }}
                  </RouterLink>
                </td>
                <td><span class="doc-type">{{ doc.doc_type }}</span></td>
                <td>
                  <ArtifactBadges
                    :is-global="doc.is_global"
                    :standing="doc.baseline_standing"
                  />
                </td>
                <td>
                  <span
                    class="status-badge"
                    :class="`status--${doc.status}`"
                  >{{ doc.status }}</span>
                </td>
              </tr>
              <tr v-if="!filteredItems.length">
                <td
                  colspan="4"
                  class="empty-row"
                >
                  <template v-if="docTypeFilter || titleFilter.trim()">
                    No documents{{ activeGroup ? ` in "${activeGroupName}"` : '' }} match the filters.
                    <button
                      type="button"
                      class="link-btn"
                      @click="docTypeFilter = ''; titleFilter = ''"
                    >
                      Clear filters
                    </button>
                  </template>
                  <template v-else-if="activeGroup">
                    No documents in "{{ groupOptions.find(g => g.slug === activeGroup)?.name ?? activeGroup }}" yet.
                  </template>
                  <template v-else>
                    No documents found.
                  </template>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.documents-page { max-width: 1100px; margin: 0 auto; }
.layout { display: flex; gap: 24px; }
.sidebar { width: 190px; flex-shrink: 0; }
.sidebar-header { display: flex; align-items: center; justify-content: space-between; margin-bottom: 6px; }
.sidebar-title {
  font-size: 11px; font-weight: 600; text-transform: uppercase; letter-spacing: .05em; color: var(--muted); }
.manage-link { font-size: 14px; color: var(--faint); text-decoration: none; }
.manage-link:hover { color: var(--text-2); }
.content { flex: 1; min-width: 0; }
.page-header { display: flex; justify-content: space-between; gap: 16px; align-items: flex-start; margin-bottom: 20px; }
.page-title { font-size: 22px; font-weight: 600; margin-bottom: 4px; }
.page-subtitle { color: var(--muted); font-size: 13px; max-width: 720px; }
.card { background: var(--surface); border: 1px solid var(--border); border-radius: 10px; }
.toolbar { display: flex; gap: 12px; padding: 16px; margin-bottom: 16px; flex-wrap: wrap; }
.toolbar-field { display: flex; flex-direction: column; gap: 6px; min-width: 180px; }
.toolbar-field--grow { flex: 1; }
.toolbar-field span {
  font-size: 11px;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--muted);
  font-weight: 700;
}
.toolbar-select, .toolbar-input {
  padding: 8px 10px;
  border: 1px solid var(--border-strong);
  border-radius: 8px;
  font-size: 13px;
}
.create-btn {
  border: 0;
  border-radius: 8px;
  background: var(--accent);
  color: var(--on-accent);
  padding: 9px 14px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  text-decoration: none;
}
.create-actions { display: flex; gap: 8px; }
.create-btn--secondary {
  background: var(--surface);
  color: var(--accent-strong);
  border: 1px solid var(--accent-border);
}
.table-card { padding: 16px; }
.result-count { color: var(--muted); font-size: 13px; margin-bottom: 12px; }
.documents-table { width: 100%; border-collapse: collapse; }
.documents-table th {
  text-align: left;
  font-size: 11px;
  text-transform: uppercase;
  color: var(--muted);
  letter-spacing: 0.05em;
  padding-bottom: 10px;
}
.documents-table td {
  padding: 12px 0;
  border-top: 1px solid var(--border);
}
.doc-type {
  display: inline-flex;
  padding: 3px 8px;
  border-radius: 999px;
  background: var(--info-soft);
  color: var(--info-text);
  font-size: 11px;
  font-weight: 700;
  text-transform: uppercase;
}
.status-badge { padding: 3px 8px; border-radius: 999px; font-size: 11px; font-weight: 600; }
.status--draft { background: var(--soft); color: var(--text-2); }
.status--accepted { background: var(--ok-soft); color: var(--ok-text); }
.status--rejected { background: var(--danger-soft); color: var(--danger-strong); }
.status--superseded { background: var(--warn-soft); color: var(--warn-text); }
.empty-row, .state-msg { color: var(--muted); }
.link-btn {
  background: none; border: none; padding: 0; margin-left: 6px;
  color: var(--accent); cursor: pointer; font: inherit; text-decoration: underline;
}
.state-msg--error { color: var(--danger); }
</style>
