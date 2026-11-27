<script lang="ts">
// Name export required for recursive template self-reference
export default { name: 'ActivityStepItem' }
</script>

<script setup lang="ts">
import { computed } from 'vue'
import EntityBindingPicker from '../../components/EntityBindingPicker.vue'
import NoteSection from './NoteSection.vue'
import StepAddRow from './StepAddRow.vue'
import { REJOIN } from './activityStepGraph'
import type { StepNote } from './activityElementMapping'

type Lane = { id: string; label: string }
type StepType = 'action' | 'decision' | 'fork' | 'partition'
type Step = { type: string; id: string; [key: string]: unknown }

const ACTION_TYPES: string[] = ['process', 'function']
const DECISION_TYPES: string[] = ['process', 'function', 'or-junction']
const FORK_TYPES: string[] = ['and-junction']

const props = defineProps<{
  step: Step
  lanes: Lane[]
  depth: number
}>()
const emit = defineEmits<{
  update: [step: Step]
  remove: []
}>()

const patch = (partial: Partial<Step>) => emit('update', { ...props.step, ...partial })
const defaultLaneId = computed(() => props.lanes[0]?.id)
const stepNote = (): StepNote | null => {
  const n = props.step.note
  return n && typeof n === 'object' ? (n as StepNote) : null
}
const setNote = (note: StepNote | null) => patch({ note: note ?? undefined })

const makeStep = (type: StepType): Step => {
  const id = `${type}-${Date.now().toString(36)}`
  if (type === 'decision') {
    return {
      type, id, condition: '', lane_id: defaultLaneId.value, then_label: 'yes', else_label: 'no', then_steps: [], else_steps: [],
    }
  }
  if (type === 'fork') return { type, id, branches: [[], []], lane_id: defaultLaneId.value }
  if (type === 'partition') return { type, id, label: '', steps: [] }
  return { type, id, label: '', lane_id: defaultLaneId.value }
}

// ── Decision branch helpers ────────────────────────────────────────────────────

const updateBranchStep = (key: 'then_steps' | 'else_steps', i: number, s: Step) => {
  const b = [...((props.step[key] as Step[]) ?? [])]
  b[i] = s
  patch({ [key]: b })
}
const removeBranchStep = (key: 'then_steps' | 'else_steps', i: number) =>
  patch({ [key]: ((props.step[key] as Step[]) ?? []).filter((_, j) => j !== i) })
const addBranchStep = (key: 'then_steps' | 'else_steps', type: StepType) =>
  patch({ [key]: [...((props.step[key] as Step[]) ?? []), makeStep(type)] })

// ── Fork helpers ───────────────────────────────────────────────────────────────

const updateForkStep = (bi: number, si: number, s: Step) =>
  patch({ branches: (props.step.branches as Step[][]).map((b, i) => i === bi ? b.map((x, j) => j === si ? s : x) : b) })
const removeForkStep = (bi: number, si: number) =>
  patch({ branches: (props.step.branches as Step[][]).map((b, i) => i === bi ? b.filter((_, j) => j !== si) : b) })
const addForkStep = (bi: number, type: StepType) =>
  patch({ branches: (props.step.branches as Step[][]).map((b, i) => i === bi ? [...b, makeStep(type)] : b) })
const addForkBranch = () => patch({ branches: [...((props.step.branches as Step[][]) ?? []), []] })
const removeForkBranch = (i: number) =>
  patch({ branches: ((props.step.branches as Step[][]) ?? []).filter((_, bi) => bi !== i) })

// ── Partition helpers ──────────────────────────────────────────────────────────

const updatePartStep = (i: number, s: Step) =>
  patch({ steps: ((props.step.steps as Step[]) ?? []).map((x, j) => j === i ? s : x) })
const removePartStep = (i: number) =>
  patch({ steps: ((props.step.steps as Step[]) ?? []).filter((_, j) => j !== i) })
const addPartStep = (type: StepType) =>
  patch({ steps: [...((props.step.steps as Step[]) ?? []), makeStep(type)] })
</script>

<template>
  <div :class="['step-item', `step-${step.type}`]">
    <!-- Where the flow goes back to a step already above this one in the outline. A nested list
         cannot draw an edge upwards, so without this the arm that loops and the arm that simply
         ends look identical — and which arm leaves the loop is the thing an author is deciding. -->
    <p
      v-if="typeof step.returns_to === 'string' && step.returns_to"
      class="returns-to"
    >
      ↩ then back to <strong>{{ step.returns_to }}</strong>
    </p>
    <!-- A branch that rejoins a step the outline has already placed. Not editable here: the step
         itself is shown where it was first placed, and this arm only says that it goes there. Two
         branches converging on one step is ordinary, and a nested list has nowhere to draw the
         second arrival. -->
    <p
      v-if="step.type === REJOIN"
      class="rejoin"
    >
      ↪ rejoins <strong>{{ String(step.label ?? step.id) }}</strong>
    </p>

    <!-- ── action ──────────────────────────────────────────────────────────── -->
    <template v-else-if="step.type === 'action'">
      <div class="action-row">
        <input
          class="inp label-inp"
          placeholder="Action label"
          :value="String(step.label ?? '')"
          @input="patch({ label: ($event.target as HTMLInputElement).value })"
        >
        <select
          class="inp lane-sel"
          :value="String(step.lane_id ?? '')"
          @change="patch({ lane_id: ($event.target as HTMLSelectElement).value || undefined })"
        >
          <option value="">
            No lane
          </option>
          <option
            v-for="l in lanes"
            :key="l.id"
            :value="l.id"
          >
            {{ l.label }}
          </option>
        </select>
      </div>
      <input
        class="inp link-inp"
        placeholder="Link URL (optional)"
        :value="String(step.link ?? '')"
        @input="patch({ link: ($event.target as HTMLInputElement).value || undefined })"
      >
      <NoteSection
        :note="stepNote()"
        @update="setNote"
      />
      <EntityBindingPicker
        :entity-id="String(step.entity_id ?? '')"
        :accepted-types="ACTION_TYPES"
        @pick="patch({ entity_id: $event ?? undefined })"
      />
    </template>

    <!-- ── decision ───────────────────────────────────────────────────────── -->
    <template v-else-if="step.type === 'decision'">
      <div class="decision-header">
        <input
          class="inp cond-inp"
          placeholder="Condition"
          :value="String(step.condition ?? '')"
          @input="patch({ condition: ($event.target as HTMLInputElement).value })"
        >
        <select
          class="inp lane-sel"
          :value="String(step.lane_id ?? '')"
          @change="patch({ lane_id: ($event.target as HTMLSelectElement).value || undefined })"
        >
          <option value="">
            No lane
          </option>
          <option
            v-for="l in lanes"
            :key="l.id"
            :value="l.id"
          >
            {{ l.label }}
          </option>
        </select>
      </div>
      <EntityBindingPicker
        :entity-id="String(step.entity_id ?? '')"
        :accepted-types="DECISION_TYPES"
        @pick="patch({ entity_id: $event ?? undefined })"
      />
      <NoteSection
        :note="stepNote()"
        @update="setNote"
      />
      <div class="branch">
        <div class="branch-hdr">
          <span class="branch-lbl">then</span>
          <input
            class="inp branch-lbl-inp"
            placeholder="then label"
            :value="String(step.then_label ?? 'yes')"
            @input="patch({ then_label: ($event.target as HTMLInputElement).value })"
          >
        </div>
        <ActivityStepItem
          v-for="(s, i) in (step.then_steps as Step[] ?? [])"
          :key="(s as Step).id"
          :step="s as Step"
          :lanes="lanes"
          :depth="depth + 1"
          @update="updateBranchStep('then_steps', i, $event)"
          @remove="removeBranchStep('then_steps', i)"
        />
        <StepAddRow @add="addBranchStep('then_steps', $event)" />
      </div>
      <div class="branch">
        <div class="branch-hdr">
          <span class="branch-lbl">else</span>
          <input
            class="inp branch-lbl-inp"
            placeholder="else label"
            :value="String(step.else_label ?? 'no')"
            @input="patch({ else_label: ($event.target as HTMLInputElement).value })"
          >
        </div>
        <ActivityStepItem
          v-for="(s, i) in (step.else_steps as Step[] ?? [])"
          :key="(s as Step).id"
          :step="s as Step"
          :lanes="lanes"
          :depth="depth + 1"
          @update="updateBranchStep('else_steps', i, $event)"
          @remove="removeBranchStep('else_steps', i)"
        />
        <StepAddRow @add="addBranchStep('else_steps', $event)" />
      </div>
    </template>

    <!-- ── fork ───────────────────────────────────────────────────────────── -->
    <template v-else-if="step.type === 'fork'">
      <EntityBindingPicker
        :entity-id="String(step.entity_id ?? '')"
        :accepted-types="FORK_TYPES"
        @pick="patch({ entity_id: $event ?? undefined })"
      />
      <NoteSection
        :note="stepNote()"
        @update="setNote"
      />
      <div
        v-for="(branch, bi) in (step.branches as Step[][])"
        :key="bi"
        class="branch"
      >
        <div class="branch-hdr">
          <span class="branch-lbl">Branch {{ bi + 1 }}</span>
          <button
            v-if="(step.branches as Step[][]).length > 2"
            class="mini-btn"
            type="button"
            @click="removeForkBranch(bi)"
          >
            ×
          </button>
        </div>
        <ActivityStepItem
          v-for="(s, si) in branch"
          :key="(s as Step).id"
          :step="s as Step"
          :lanes="lanes"
          :depth="depth + 1"
          @update="updateForkStep(bi, si, $event)"
          @remove="removeForkStep(bi, si)"
        />
        <StepAddRow @add="addForkStep(bi, $event)" />
      </div>
      <button
        class="mini-btn"
        type="button"
        @click="addForkBranch"
      >
        + Branch
      </button>
    </template>

    <!-- ── partition ──────────────────────────────────────────────────────── -->
    <template v-else-if="step.type === 'partition'">
      <input
        class="inp label-inp"
        placeholder="Partition label"
        :value="String(step.label ?? '')"
        @input="patch({ label: ($event.target as HTMLInputElement).value })"
      >
      <NoteSection
        :note="stepNote()"
        @update="setNote"
      />
      <ActivityStepItem
        v-for="(s, i) in (step.steps as Step[] ?? [])"
        :key="(s as Step).id"
        :step="s as Step"
        :lanes="lanes"
        :depth="depth + 1"
        @update="updatePartStep(i, $event)"
        @remove="removePartStep(i)"
      />
      <StepAddRow @add="addPartStep($event)" />
    </template>

    <button
      class="mini-btn remove-btn"
      type="button"
      @click="emit('remove')"
    >
      ×
    </button>
  </div>
</template>

<style scoped>
.rejoin {
  margin: 2px 0 4px;
  font-size: 12px;
  color: var(--muted);
}
.returns-to {
  margin: 2px 0 4px;
  font-size: 12px;
  color: var(--muted);
}
.step-item {
  display: flex; flex-direction: column; gap: 6px;
  padding: 6px 8px; border-radius: 6px; border: 1px solid var(--border);
  background: var(--hover); position: relative;
}
.step-action    { background: var(--info-soft); border-color: var(--info-border); }
.step-decision  { background: var(--warn-soft); border-color: var(--warn-border); }
.step-fork      { background: var(--ok-soft); border-color: var(--ok-border); }
.step-partition { background: var(--violet-soft); border-color: var(--violet-border); }

.inp { padding: 4px 6px; border: 1px solid var(--border-strong); border-radius: 4px; font-size: 13px;
  box-sizing: border-box; }
.action-row   { display: flex; gap: 6px; }
.label-inp    { flex: 1 1 140px; min-width: 0; }
.link-inp     { width: 100%; }
.cond-inp     { flex: 1 1 140px; min-width: 0; }
.lane-sel     { flex: 0 1 110px; }

.decision-header { display: flex; gap: 6px; }
.branch {
  display: flex; flex-direction: column; gap: 4px;
  padding: 6px; border: 1px solid var(--border); border-radius: 4px;
  background: var(--overlay);
}
.branch-hdr { display: flex; align-items: center; gap: 6px; }
.branch-lbl { font-size: 10px; font-weight: 700; text-transform: uppercase; letter-spacing: .05em; color: var(--faint); white-space: nowrap; }
.branch-lbl-inp { flex: 1; min-width: 0; }

.mini-btn { min-width: 28px; height: 28px; border: 1px solid var(--border-strong); background: var(--surface); border-radius: 6px; cursor: pointer; font-size: 13px; }
.remove-btn { position: absolute; top: 4px; right: 4px; }
</style>
