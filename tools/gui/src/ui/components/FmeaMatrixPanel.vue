<script setup lang="ts">
import { apiUrl } from '../../adapters/http/apiAddress'
/**
 * The failure-mode matrix for one analysis: candidate elements down, failure guidewords across.
 *
 * Rows arrive already assembled — cell state, effective factors with their basis, the priority
 * band, whether occurrence is even being asked for, and each row's next action all come from the
 * server, so this view renders decisions rather than making them.
 *
 * Two deliberate differences from a conventional FMEA worksheet are stated in the header rather
 * than left for a practitioner to discover: there is no risk priority number, and the detection
 * axis runs the other way. An expert who thinks the tool is wrong about those stops trusting the
 * derived values too.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import FmeaMatrixCell from './FmeaMatrixCell.vue'
import FmeaStructuralGaps from './FmeaStructuralGaps.vue'
import {
  coverageLine,
  elementHeading,
  elementRoute,
  guidewordLabel,
  NOTHING_READ,
  withPage,
  worklistOrder,
} from '../views/AssuranceFmeaView.helpers'
import type { CellView, MatrixSoFar } from '../views/AssuranceFmeaView.helpers'
import { decodeFmeaMatrix } from '../../domain/schemas/assurance-fmea'

const props = defineProps<{
  /** The FMEA this grid belongs to. Required: there is one matrix per FMEA analysis, and a grid
   *  with no analysis named was a drawing of every FMEA at once — with two analyses it showed both
   *  their rows in one table and read like a single ranking. The page shows an analysis picker
   *  until one is chosen rather than requesting an unscoped matrix. */
  analysisId: string
}>()

const matrix = ref<MatrixSoFar>(NOTHING_READ)
const locked = ref(false)
const loaded = ref(false)
// One failure mode open at a time: the form carries the basis digest of the failure mode it was
// opened from, and two open at once invites filing a judgement against the other's. `null` means
// nothing is open.
const recording = ref<string | null>(null)

const ordered = computed(() => worklistOrder(matrix.value.rows))
const coverage = computed(() => coverageLine(matrix.value.rows))
const guidewords = computed(
  () => matrix.value.rows[0]?.cells.map((cell: CellView) => cell.guideword) ?? [])

function pageUrl(cursor: string | null): string {
  const base = apiUrl(`/api/assurance/analyses/${encodeURIComponent(props.analysisId)}/matrix`)
  return cursor === null ? base : `${base}?cursor=${encodeURIComponent(cursor)}`
}

/** Every page, in order. The worklist ranks the whole matrix, so it is shown once all of it is
 *  read; each request stays the size of one page. */
async function load() {
  loaded.value = false
  let soFar = NOTHING_READ
  let cursor: string | null = null
  do {
    const resp = await fetch(pageUrl(cursor))
    if (resp.status === 423) {
      locked.value = true
      loaded.value = true
      return
    }
    // A page that failed leaves the grid as it was rather than showing the pages before it: a
    // partial worklist would read as the whole one.
    if (!resp.ok) {
      loaded.value = true
      return
    }
    // Decoded, not cast: the cast asserted a shape nothing checked, and a grid that silently drops
    // its rows renders as a clean sheet — the one thing this surface must never do.
    const page = decodeFmeaMatrix(await resp.json())
    soFar = withPage(soFar, page)
    cursor = page.next_cursor
  } while (cursor !== null)
  matrix.value = soFar
  loaded.value = true
}

async function onRecorded() {
  recording.value = null
  // Reloaded rather than patched in place: recording an occurrence can move the priority band, and
  // can stop the field being asked for at all. Both are the server's decisions.
  await load()
}

onMounted(() => { void load() })
watch(() => props.analysisId, () => { void load() })
</script>

<template>
  <section class="fmea-panel">
    <p
      v-if="locked"
      class="fmea-locked"
    >
      The assurance store is locked.
    </p>

    <template v-else-if="loaded">
      <p class="fmea-coverage">
        {{ coverage }}
      </p>

      <p
        v-if="!ordered.length"
        class="fmea-empty"
      >
        No candidate elements yet. Elements appear here once a control structure names them.
        Where the architecture graph shows an element to be load-bearing that no analysis has
        reached, verification reports it — with what relies on it — rather than adding a blank row.
      </p>

      <table
        v-else
        class="fmea-table"
      >
        <thead>
          <tr>
            <th class="fmea-element">
              Element
            </th>
            <th
              v-for="guideword in guidewords"
              :key="guideword"
            >
              {{ guidewordLabel(guideword) }}
            </th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="row in ordered"
            :key="row.element_id"
          >
            <th class="fmea-element">
              <RouterLink
                v-if="elementRoute(row)"
                class="fmea-element-name fmea-element-link"
                :to="elementRoute(row)!"
              >
                {{ elementHeading(row).primary }}
              </RouterLink>
              <span
                v-else
                class="fmea-element-name"
              >{{ elementHeading(row).primary }}</span>
              <span
                v-if="elementHeading(row).secondary"
                class="fmea-element-id"
              >{{ elementHeading(row).secondary }}</span>
              <span class="fmea-nominated">{{ row.nominated_by.join(', ') }}</span>
            </th>
            <FmeaMatrixCell
              v-for="cell in row.cells"
              :key="cell.guideword"
              :cell="cell"
              :scale="matrix.occurrenceScale"
              :recording-node-id="recording"
              :next-actions="matrix.nextActions"
              @open="(nodeId) => { recording = nodeId }"
              @close="recording = null"
              @recorded="onRecorded"
            />
          </tr>
        </tbody>
      </table>

      <FmeaStructuralGaps />
    </template>
  </section>
</template>


<style scoped>
.fmea-panel {
  padding: 20px;
}
.fmea-title {
  font-size: 20px;
  margin: 0 0 8px;
}
.fmea-note,
.fmea-coverage,
.fmea-empty,
.fmea-locked {
  font-size: 13px;
  color: var(--text-2);
  margin: 0 0 12px;
  max-width: 70ch;
}
.fmea-table {
  border-collapse: collapse;
  width: 100%;
  font-size: 12px;
}
.fmea-table th,
.fmea-table td {
  border: 1px solid var(--border);
  padding: 6px 8px;
  text-align: left;
  vertical-align: top;
}
.fmea-element {
  white-space: nowrap;
}
.fmea-element-name {
  display: block;
  font-weight: 600;
}
/* Reads as the heading it is until pointed at — the row is about this element, and the link is a
   way out of the matrix rather than the point of the cell. */
.fmea-element-link {
  color: inherit;
  text-decoration: none;
}
.fmea-element-link:hover,
.fmea-element-link:focus-visible {
  color: var(--accent);
  text-decoration: underline;
}
/* The id is demoted, never dropped: it is what an analyst quotes in a review. */
.fmea-element-id {
  display: block;
  font-size: 11px;
  color: var(--faint);
  font-family: monospace;
}
.fmea-nominated {
  display: block;
  font-size: 11px;
  color: var(--muted);
}
</style>
