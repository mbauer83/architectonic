<script setup lang="ts">
/**
 * One cell of the failure-mode matrix: an (element, guideword) pair and what it currently says.
 *
 * Its own component because a cell has a great deal to convey in very little space — which of three
 * states it is in, each visible factor with where its value came from, what to do next, and the one
 * judgement a person can enter — while the view around it is only laying out the grid.
 *
 * A cell holds every failure mode written against its pair, so each one shows its own factors, its
 * own next action and its own recorder. The cell's colour and label are its standing over all of
 * them, which the server decided.
 *
 * Every decision shown here was made by the server: whether occurrence is asked for at all, which
 * factors are visible, what the next action is. Nothing is derived locally, so the matrix a person
 * reads cannot disagree with the matrix an agent reads.
 */
import FmeaOccurrenceRecorder from './FmeaOccurrenceRecorder.vue'
import {
  awaitsOccurrence,
  basisGlyph,
  basisTooltip,
  cellClass,
  cellLabel,
  isRecordingFailureMode,
  nextActionText,
  rationaleDraft,
  visibleFactors,
} from '../views/AssuranceFmeaView.helpers'
import type { CellView } from '../views/AssuranceFmeaView.helpers'
import type { FmeaOccurrenceEvidence } from '../../domain/schemas/assurance-fmea'

defineProps<{
  cell: CellView
  scale: readonly string[]
  /** The failure mode whose recorder is open anywhere in the grid, or null. */
  recordingNodeId: string | null
  /** The matrix's evidence table, which a failure mode's `evidence_key` names an entry of. */
  evidence: Readonly<Record<string, FmeaOccurrenceEvidence>>
  /** The sentence behind each next-action key, stated once for the whole matrix. */
  nextActions: Readonly<Record<string, string>>
}>()

const emit = defineEmits<{ open: [nodeId: string]; close: []; recorded: [] }>()
</script>

<template>
  <td :class="cellClass(cell)">
    <span class="cell-label">{{ cellLabel(cell) }}</span>

    <div
      v-for="failureMode in cell.failure_modes"
      :key="failureMode.node_id"
      class="cell-failure-mode"
    >
      <span
        v-if="cell.failure_modes.length > 1"
        class="cell-node"
      >{{ failureMode.node_id }}</span>

      <span
        v-if="failureMode.state === 'not-credible' && failureMode.dismissal.reason"
        class="cell-reason"
        :title="`Dismissed by ${failureMode.dismissal.by}: ${failureMode.dismissal.reason}`"
      >why</span>

      <span
        v-if="failureMode.state === 'recorded'"
        class="cell-factors"
      >
        <span
          v-for="factor in visibleFactors(failureMode)"
          :key="factor"
          class="cell-factor"
          :title="basisTooltip(factor, failureMode.factors[factor])"
        >
          {{ failureMode.factors[factor].value ?? '—' }}
          <span class="cell-basis">{{ basisGlyph(failureMode.factors[factor].basis) }}</span>
        </span>
      </span>

      <span
        v-if="nextActionText(failureMode.next_action_key, nextActions)"
        class="cell-next"
      >{{ nextActionText(failureMode.next_action_key, nextActions) }}</span>

      <button
        v-if="awaitsOccurrence(failureMode) && !isRecordingFailureMode(recordingNodeId, failureMode)"
        type="button"
        class="cell-record"
        @click="emit('open', failureMode.node_id)"
      >
        Record occurrence
      </button>

      <FmeaOccurrenceRecorder
        v-if="isRecordingFailureMode(recordingNodeId, failureMode)"
        :failure-mode="failureMode"
        :rationale-draft="rationaleDraft(failureMode, evidence)"
        :scale="scale"
        @recorded="emit('recorded')"
        @cancelled="emit('close')"
      />
    </div>

    <span
      v-if="!cell.failure_modes.length && nextActionText(cell.next_action_key, nextActions)"
      class="cell-next"
    >{{ nextActionText(cell.next_action_key, nextActions) }}</span>
  </td>
</template>

<style scoped>
/* Moved verbatim from the matrix view with the cell itself: the state colours are decisions, not
   decoration, and re-choosing them here would quietly change what a reader sees. */
td {
  border: 1px solid var(--border);
  padding: 6px 8px;
  text-align: left;
  vertical-align: top;
  font-size: 12px;
}
.cell-label {
  display: block;
  font-weight: 600;
  text-transform: capitalize;
}
/* Untouched and not-credible must never be confusable: one has been looked at. */
.cell-untouched {
  background: var(--surface);
  color: var(--faint);
  border-style: dashed;
}
.cell-not-credible {
  background: var(--soft);
  color: var(--text-2);
}
/* `indeterminate` is deliberately unlike every band — an unrated row is a gap, not a quiet one. */
.cell-indeterminate {
  background: repeating-linear-gradient(
    45deg, var(--surface), var(--surface) 6px, var(--indigo-soft) 6px, var(--indigo-soft) 12px
  );
  color: var(--indigo-text);
}
.cell-high {
  background: var(--danger-soft);
  color: var(--danger-strong);
}
.cell-medium {
  background: var(--warn-soft);
  color: var(--warn-text);
}
.cell-low {
  background: var(--ok-soft);
  color: var(--ok-text);
}
.cell-factors {
  display: flex;
  gap: 8px;
  margin-top: 4px;
}
.cell-factor {
  font-size: 11px;
}
.cell-basis {
  color: var(--muted);
}
.cell-reason {
  font-size: 11px;
  text-decoration: underline dotted;
  cursor: help;
}
.cell-failure-mode + .cell-failure-mode {
  margin-top: 6px;
  padding-top: 6px;
  border-top: 1px dotted var(--border);
}
/* Shown only where a cell holds more than one failure mode, so each block says whose it is. */
.cell-node {
  display: block;
  font-size: 10px;
  font-family: monospace;
  color: var(--muted);
}
.cell-next {
  display: block;
  margin-top: 4px;
  font-size: 11px;
  font-style: italic;
}
.cell-record { margin-top: 4px; padding: 3px 7px; border: 1px solid var(--accent-strong); border-radius: 4px;
  background: var(--surface); color: var(--accent-strong); font: inherit; font-size: 11px; cursor: pointer; }
</style>
