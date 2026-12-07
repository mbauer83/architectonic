<script setup lang="ts">
import { apiUrl } from '../../adapters/http/apiAddress'
/**
 * Component vulnerabilities for one architecture entity: the findings of its
 * ACTIVE signal snapshot, grouped under the component they affect.
 *
 * Reached primarily from the entity's own detail page — the anchor is where an
 * architect is already standing when they ask "what is wrong with this thing?".
 * Each vulnerability links onward to the entities it affects, so a finding is a
 * starting point for navigation rather than a dead end.
 */
import { walkEveryPage, type PageEnvelope } from '../../adapters/http/pageWalk'
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import {
  emptyMessage, findingVex, groupByComponent, vulnerabilityKey, vulnerabilityLabel, withheldNote,
  type FindingsPayload, type SecurityFinding,
} from './SecurityFindingsView.helpers'
import { entityDetailRoute } from '../router/artifactRoutes'

/** One page of the findings surface, as served. */
type FindingsPage = PageEnvelope<SecurityFinding> & Omit<FindingsPayload, 'items' | 'total'>

const route = useRoute()
// Required by this view's route, so there is no absent case to carry. The fallback that used to be
// here existed for the list route, which mounted this component with no anchor and got a header
// reading "Active signal snapshot for" and an empty link; that route has its own view now.
const anchorId = computed(() => route.params.archArtifactId as string)

const payload = ref<FindingsPayload | null>(null)
const loading = ref(false)
const error = ref<string | null>(null)

const groups = computed(() => groupByComponent(payload.value?.items ?? []).map((group) => ({
  ...group,
  findings: group.findings.map((finding) => ({ ...finding, vex: findingVex(finding) })),
})))
const withheld = computed(() => (payload.value ? withheldNote(payload.value) : null))
const empty = computed(() => (payload.value ? emptyMessage(payload.value) : null))

async function load() {
  loading.value = true
  error.value = null
  try {
    const read = await walkEveryPage<SecurityFinding, FindingsPage>(
      apiUrl(`/api/assurance/arch-artifacts/${encodeURIComponent(anchorId.value)}/security-findings`))
    if (!read.ok && read.status === 423) { error.value = 'The assurance store is locked.'; return }
    if (!read.ok) { error.value = `HTTP ${read.status}`; return }
    payload.value = { ...read.envelope, items: read.items }
  } catch (e) {
    error.value = String(e)
  } finally {
    loading.value = false
  }
}

watch(anchorId, load, { immediate: true })
</script>

<template>
  <section class="findings-view">
    <header>
      <h1>Component vulnerabilities</h1>
      <p class="anchor">
        Active signal snapshot for
        <RouterLink :to="entityDetailRoute(anchorId)">
          <code>{{ anchorId }}</code>
        </RouterLink>
      </p>
    </header>

    <p
      v-if="loading"
      class="status"
    >
      Loading…
    </p>
    <p
      v-else-if="error"
      class="status error"
      role="alert"
    >
      {{ error }}
    </p>

    <template v-else-if="payload">
      <p
        v-if="withheld"
        class="status withheld"
        role="status"
      >
        {{ withheld }}
      </p>
      <p
        v-if="empty"
        class="status empty"
      >
        {{ empty }}
      </p>

      <p
        v-else
        class="summary"
        data-testid="findings-summary"
      >
        {{ payload.total ?? 0 }} finding{{ (payload.total ?? 0) === 1 ? '' : 's' }}
        across {{ groups.length }} component{{ groups.length === 1 ? '' : 's' }}
      </p>

      <article
        v-for="group in groups"
        :key="group.componentPurl || group.componentName"
        class="component"
        data-testid="component-group"
      >
        <h2>
          {{ group.componentName }}
          <span
            class="directness"
            :class="`directness--${group.directness}`"
          >
            {{ group.directness }}
          </span>
        </h2>
        <p class="purl">
          <code>{{ group.componentPurl }}</code>
        </p>

        <table>
          <!-- Every component renders its own table, so with the default
               content-based layout each one sized its columns independently and
               the grids did not line up down the page (a 19-character GHSA id
               shifted Severity ~46px right of a 15-character PYSEC one). Fixed
               layout plus explicit widths gives every group identical geometry. -->
          <colgroup>
            <col>
            <col class="col-severity">
            <col class="col-cvss">
            <col class="col-applicability">
            <col class="col-vex">
          </colgroup>
          <thead>
            <tr>
              <th scope="col">
                Vulnerability
              </th>
              <th scope="col">
                Severity
              </th>
              <th scope="col">
                CVSS
              </th>
              <th scope="col">
                Applicability
              </th>
              <th scope="col">
                VEX assessment
              </th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="finding in group.findings"
              :key="finding.finding_id"
              data-testid="finding-row"
            >
              <td>
                <RouterLink
                  :to="`/assurance/security/vulnerability?id=${encodeURIComponent(vulnerabilityKey(finding))}`"
                  data-testid="vulnerability-link"
                >
                  {{ vulnerabilityLabel(finding) }}
                </RouterLink>
              </td>
              <td>
                <span
                  class="band"
                  :class="`band--${finding.severity_band ?? 'unknown'}`"
                >{{ finding.severity_band ?? 'unknown' }}</span>
              </td>
              <td>{{ finding.cvss_score ?? '—' }}</td>
              <td>{{ finding.applicability ?? 'applicable' }}</td>
              <td>
                <details
                  v-if="finding.vex.details"
                  class="vex-detail"
                >
                  <summary>{{ finding.vex.statusLabel }}</summary>
                  <dl>
                    <dt>Justification</dt>
                    <dd>{{ finding.vex.details.justification || 'No justification recorded' }}</dd>
                    <dt>Author</dt>
                    <dd>{{ finding.vex.details.author }}</dd>
                  </dl>
                </details>
                <span v-else>{{ finding.vex.statusLabel }}</span>
              </td>
            </tr>
          </tbody>
        </table>
      </article>
    </template>
  </section>
</template>

<style scoped>
.findings-view { padding: 1rem 1.25rem; max-width: 68rem; }
header h1 { margin: 0 0 0.25rem; font-size: 1.25rem; }
.anchor { margin: 0 0 1rem; color: var(--muted); font-size: 0.9rem; }
.status { padding: 0.5rem 0.75rem; border-radius: 4px; font-size: 0.9rem; }
.status.error { background: var(--danger-soft); color: var(--danger-strong); }
.status.withheld { background: var(--warn-soft); color: var(--warn-text); }
.status.empty { background: var(--soft); color: var(--text-2); }
.summary { color: var(--muted); font-size: 0.9rem; margin: 0.5rem 0 1rem; }
.component { border: 1px solid var(--border); border-radius: 6px;
  padding: 0.75rem 1rem; margin-bottom: 1rem; }
.component h2 { margin: 0; font-size: 1rem; display: flex; align-items: center; gap: 0.5rem; }
.purl { margin: 0.15rem 0 0.6rem; font-size: 0.8rem; color: var(--muted); }
.directness { font-size: 0.7rem; text-transform: uppercase; letter-spacing: 0.04em;
  padding: 0.1rem 0.4rem; border-radius: 999px; background: var(--soft); color: var(--text-2); }
.directness--direct { background: var(--accent-soft); color: var(--type-text); }
.directness--transitive { background: var(--violet-soft); color: var(--violet-text); }
table { width: 100%; border-collapse: collapse; font-size: 0.9rem;
  table-layout: fixed; }
.col-severity { width: 7.5rem; }
.col-cvss { width: 5rem; }
.col-applicability { width: 9rem; }
.col-vex { width: 12rem; }
.vex-detail summary { cursor: pointer; }
.vex-detail dl { margin: 0.4rem 0 0; }
.vex-detail dt { font-weight: 600; }
.vex-detail dd { margin: 0 0 0.4rem; overflow-wrap: anywhere; }
/* Fixed layout will not grow for a long id, so wrap instead of overflowing. */
tbody td:first-child { overflow-wrap: anywhere; }
th { text-align: left; font-weight: 600; color: var(--muted);
  border-bottom: 1px solid var(--border); padding: 0.3rem 0.4rem; }
td { padding: 0.3rem 0.4rem; border-bottom: 1px solid var(--hair); }
.band { font-size: 0.75rem; padding: 0.1rem 0.45rem; border-radius: 999px; background: var(--soft); }
.band--critical { background: var(--danger-soft); color: var(--danger-strong); }
.band--high { background: var(--danger-soft); color: var(--danger-strong); }
.band--medium { background: var(--warn-soft); color: var(--warn-text); }
.band--low { background: var(--ok-soft); color: var(--ok-text); }
</style>
