<script setup lang="ts">
/**
 * The structure canvas's edit bar (CC-L2): Undo — its tooltip naming the step (CC-B15) — Redo, ▤ Shapes, then at the
 * right the count of changes (opening what Save will write, CC-B13), Discard and Save. *Done* is the page header's.
 * Nothing about layout where order is the layout (OD-nochip). Names no type.
 */
import { computed, ref } from 'vue'
import DiagramChangeList from './DiagramChangeList.vue'
import type { StructureEditing } from '../composables/useStructureEditing'

const props = defineProps<{ session: StructureEditing; panelOpen: boolean }>()
const emit = defineEmits<{ shapes: []; save: [] }>()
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
    <button
      type="button"
      :disabled="!session.canUndo.value"
      :title="session.undoName.value ? `Undo: ${session.undoName.value}` : 'Undo'"
      @click="session.undo"
    >
      Undo
    </button>
    <button
      type="button"
      :disabled="!session.canRedo.value"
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
        :confirming="false"
        :saving="session.saving.value"
      />
    </span>
    <button
      type="button"
      :disabled="!session.canUndo.value"
      @click="session.discard"
    >
      Discard
    </button>
    <button
      type="button"
      class="primary"
      :disabled="!session.canUndo.value || session.saving.value || session.drawing.value"
      @click="emit('save')"
    >
      Save
    </button>
  </div>
</template>

<style scoped>
.bar { display: flex; align-items: center; gap: 6px; padding: 6px 10px; border: 1px solid var(--border);
  border-radius: 8px; background: var(--surface); }
.bar button { padding: 4px 10px; border: 1px solid var(--border); border-radius: 6px; background: none;
  color: inherit; font: inherit; cursor: pointer; }
.bar button:disabled { opacity: .5; cursor: default; }
.bar button[aria-pressed="true"] { background: var(--accent-soft, rgba(37, 99, 235, .1)); }
.bar button.primary { background: var(--accent, #2563eb); border-color: var(--accent, #2563eb); color: #fff; }
.bar__grow { flex: 1; }
.bar__list { position: relative; }
.bar .bar__count { border-color: transparent; color: var(--accent, #2563eb); }
.bar__count::after { content: ' ▾'; }
</style>
