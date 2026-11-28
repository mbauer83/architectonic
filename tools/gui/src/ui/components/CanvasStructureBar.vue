<script setup lang="ts">
/**
 * The structure canvas's edit bar (CC-L2): Undo and Redo — their tooltips naming the step (CC-B15) — ▤ Shapes, then
 * at the right the count of changes (opening what Save will write, CC-B13), Discard and Save. *Done* is the page
 * header's.
 * Nothing about layout where order is the layout (OD-nochip). Names no type.
 */
import { computed, ref } from 'vue'
import DiagramChangeList from './DiagramChangeList.vue'
import EditBarQuestion from './EditBarQuestion.vue'
import type { EditSessionExits } from '../composables/useEditSessionExits'
import type { LinkedDiagram } from '../../domain/canvasMenu'
import { redoTitle, undoTitle } from '../../domain/layout/sessionSteps'
import type { StructureEditing } from '../composables/useStructureEditing'

const props = defineProps<{
  session: StructureEditing
  exits: EditSessionExits
  /** The diagram an open waits on while the leave question asks about it (SQ-ref3). */
  opening: LinkedDiagram | null
  panelOpen: boolean
}>()
const emit = defineEmits<{ shapes: []; save: []; 'new-tab': []; 'cancel-open': [] }>()
/** What Save will write, opened from the count — the same list as ArchiMate's; it has no Layout group here, since
 * a structure canvas writes no layout (owner OD-no-layout-group). */
const listOpen = ref(false)
const count = computed(() => {
  const changes = props.session.changes.value.length
  return changes === 0 ? 'No changes' : `${changes} change${changes === 1 ? '' : 's'}`
})
</script>

<template>
  <div
    class="bar"
    role="toolbar"
    aria-label="Edit bar"
  >
    <EditBarQuestion
      v-if="exits.leaving.value && opening"
      :label="`Open ${opening.name}`"
      data-testid="open-choice"
    >
      <!-- Nothing is discarded without the word Discard on its button; a new tab loses nothing: it has the focus. -->
      <strong>Open “{{ opening.name }}”?</strong> This diagram has {{ count.toLowerCase() }} unsaved.
      <button
        type="button"
        class="primary"
        data-autofocus
        data-testid="open-in-new-tab"
        @click="emit('new-tab')"
      >
        Open in a new tab
      </button>
      <button
        type="button"
        :disabled="session.saving.value"
        data-testid="save-and-open"
        @click="exits.saveAndExit"
      >
        Save and open
      </button>
      <button
        type="button"
        class="danger"
        data-testid="discard-and-open"
        @click="exits.discardAndExit"
      >
        Discard and open
      </button>
      <button
        type="button"
        data-testid="open-cancel"
        @click="emit('cancel-open')"
      >
        Cancel <kbd>Esc</kbd>
      </button>
    </EditBarQuestion>
    <EditBarQuestion
      v-else-if="exits.leaving.value"
      label="Leaving edit mode"
      data-testid="leave-choice"
    >
      <strong>Discard and exit edit mode?</strong> {{ count }} unsaved.
      <button
        type="button"
        class="primary"
        :disabled="session.saving.value"
        data-autofocus
        data-testid="save-and-exit"
        @click="exits.saveAndExit"
      >
        Save and exit
      </button>
      <button
        type="button"
        class="danger"
        data-testid="discard-and-exit"
        @click="exits.discardAndExit"
      >
        Discard and exit
      </button>
      <button
        type="button"
        data-testid="keep-editing"
        @click="exits.keepEditing"
      >
        Keep editing <kbd>Esc</kbd>
      </button>
    </EditBarQuestion>
    <EditBarQuestion
      v-else-if="exits.discarding.value"
      label="Discarding changes"
      data-testid="discard-choice"
    >
      <strong>Discard {{ count.toLowerCase() }}?</strong> The diagram goes back to its last save.
      <button
        type="button"
        data-autofocus
        data-testid="discard-cancel"
        @click="exits.cancelDiscard"
      >
        Cancel <kbd>Esc</kbd>
      </button>
      <button
        type="button"
        class="danger"
        data-testid="discard-confirm"
        @click="exits.confirmDiscard"
      >
        Discard
      </button>
    </EditBarQuestion>
    <template v-else>
      <button
        type="button"
        :disabled="!session.canUndo.value"
        :title="undoTitle(session.undoStep.value)"
        @click="session.undo"
      >
        Undo
      </button>
      <button
        type="button"
        :disabled="!session.canRedo.value"
        :title="redoTitle(session.redoStep.value)"
        @click="session.redo"
      >
        Redo
      </button>
      <button
        type="button"
        :aria-pressed="panelOpen"
        data-testid="shapes-toggle"
        @click="emit('shapes')"
      >
        ▤ Shapes
      </button>
      <span class="bar__grow" />
      <span class="bar__list">
        <button
          type="button"
          class="bar__count"
          data-testid="structure-changes"
          :aria-expanded="listOpen"
          :disabled="session.changes.value.length === 0"
          @click="listOpen = !listOpen"
        >{{ count }}</button>
        <DiagramChangeList
          v-if="listOpen && session.changes.value.length"
          :changes="session.changes.value"
          :blocking="session.hold.value?.rows ?? []"
          :confirming="false"
          :saving="session.saving.value"
        />
      </span>
      <span
        v-if="session.hold.value"
        class="bar__hold"
        role="status"
        data-testid="save-hold"
      >{{ session.hold.value.hint }}</span>
      <button
        type="button"
        :disabled="!session.canUndo.value"
        @click="exits.askDiscard"
      >
        Discard
      </button>
      <button
        type="button"
        class="primary"
        :disabled="!session.canUndo.value || session.saving.value || session.drawing.value
          || session.hold.value !== null"
        :title="session.hold.value?.hint"
        @click="emit('save')"
      >
        Save
      </button>
    </template>
  </div>
</template>

<style scoped>
.bar { display: flex; align-items: center; gap: 6px; padding: 6px 10px; border: 1px solid var(--border);
  border-radius: 8px; background: var(--surface); }
.bar button { padding: 4px 10px; border: 1px solid var(--border); border-radius: 6px; background: none;
  color: inherit; font: inherit; cursor: pointer; }
.bar button:disabled { opacity: .5; cursor: default; }
.bar button[aria-pressed="true"] { background: var(--accent-soft, rgba(37, 99, 235, .1)); }
.bar button.danger { border-color: var(--danger, #b91c1c); color: var(--danger, #b91c1c); }
.bar button.primary { background: var(--accent, #2563eb); border-color: var(--accent, #2563eb); color: #fff; }
.bar__grow { flex: 1; }
.bar__list { position: relative; }
.bar .bar__count { border-color: transparent; color: var(--accent, #2563eb); }
.bar__count::after { content: ' ▾'; }
.bar__hold { color: var(--danger, #b91c1c); font-size: 12px; }
</style>
