<script setup lang="ts">
/** Page header for the diagram detail view: back link, title, download menu, and the
 * promote/edit/sync/delete action row. Pure display + button clicks emitted up — the sync
 * and delete flows themselves live in DiagramSyncPanel/DiagramDeletePanel.
 *
 * A diagram edited on its canvas enters edit mode in place: *Edit* emits `edit`, and while editing the
 * same place holds *Done* (`Esc`) and nothing else leaves the header — download, promote, sync and
 * delete act on the stored diagram, which is not what is on the screen. */
import type { DiagramDetail } from '../../domain'
import { EMPTY_READING_LENS, type ReadingLens } from '../../domain/readingLens'
import { computed, inject, ref } from 'vue'
import { useRouter } from 'vue-router'
import PermittedButton from './PermittedButton.vue'
import DiagramDownloadMenu from './DiagramDownloadMenu.vue'
import DiagramAutoLayoutDialog from './DiagramAutoLayoutDialog.vue'
import DiagramCanvasWithheldNotice from './DiagramCanvasWithheldNotice.vue'
import { toastKey } from '../keys'
import { useCan, useCommandPermission } from '../composables/usePermissions'
import { useArtifactWrites } from '../composables/useArtifactWrites'
import { DIAGRAM_OPERATIONS } from '../../domain/canvasCommands'

const props = withDefaults(defineProps<{
  detail: DiagramDetail
  diagramId: string
  editPath: string
  isGlobalDiagram: boolean
  /** The reader's ad-hoc reading, so the download exports the picture on screen rather than the
   * authored one. Defaulted, because the listing view mounts this header with no reading at all. */
  lens?: ReadingLens
  /** Edited on its canvas, on this page, rather than on the editor's own page. */
  editsOnCanvas?: boolean
  editing?: boolean
  /** Written by hand, and may be given up for a generated body arranged on the canvas. */
  laysOutAutomatically?: boolean
  /** Its type allows the portable file, which the download menu then offers. */
  portable?: boolean
}>(), {
  lens: () => EMPTY_READING_LENS, editsOnCanvas: false, editing: false, laysOutAutomatically: false, portable: false,
})
/** *laid-out*: the hand-written body was given up for a generated one, so the diagram is to be read again. */
const emit = defineEmits<{ sync: []; delete: []; edit: []; done: []; 'laid-out': [] }>()
const toast = inject(toastKey, () => undefined)
const router = useRouter()
/** What editing on the canvas saves through, and what laying out automatically is: offered as they are permitted. */
const canEdit = useCan('diagrams_replace_diagram')
const permit = useCommandPermission(DIAGRAM_OPERATIONS)
const canLayOut = computed(() => permit.value('page.lay-out-automatically'))
const writes = useArtifactWrites(() => props.isGlobalDiagram)

/** *Lay out automatically…* (A-02.42): asked in its dialog; once done, Edit on the canvas is offered. */
const layingOut = ref(false)
const laidOut = () => {
  layingOut.value = false
  emit('laid-out')
  toast('Laid out automatically. It is arranged on its canvas from now on.', 'info', 10000,
    { label: 'Edit', run: () => emit('edit') })
}
</script>

<template>
  <div class="page-hdr">
    <RouterLink
      to="/diagrams"
      class="back"
    >
      ← Diagrams
    </RouterLink>
    <h1 class="pg-title">
      {{ detail.name }}
    </h1>
    <button
      v-if="editing"
      type="button"
      class="done-btn"
      data-testid="diagram-done"
      @click="emit('done')"
    >
      Done <kbd>Esc</kbd>
    </button>
    <template v-else>
      <DiagramDownloadMenu
        :diagram-id="diagramId"
        :lens="lens"
        :portable="portable"
      />
      <PermittedButton
        v-if="!isGlobalDiagram"
        operation="promotion_execute_promotion"
        class="promote-btn"
        data-testid="diagram-promote"
        @click="router.push({ path: '/promote', query: { diagram_id: diagramId } })"
      >
        ↑ Promote to Enterprise
      </PermittedButton>
      <button
        v-if="editsOnCanvas"
        type="button"
        class="edit-btn"
        data-testid="diagram-edit"
        :disabled="!canEdit.allowed"
        :title="canEdit.allowed ? undefined : canEdit.reason"
        @click="emit('edit')"
      >
        Edit
      </button>
      <RouterLink
        v-else-if="!laysOutAutomatically"
        :to="{ path: editPath, query: { id: diagramId } }"
        class="edit-btn"
      >
        Edit
      </RouterLink>
      <button
        v-if="laysOutAutomatically"
        type="button"
        class="edit-btn"
        data-testid="diagram-lay-out"
        :disabled="!canLayOut.allowed"
        :title="canLayOut.allowed ? 'Give the hand-written picture up for a generated one, arranged on the canvas'
          : canLayOut.reason"
        @click="layingOut = true"
      >
        Lay out automatically…
      </button>
      <PermittedButton
        v-if="!isGlobalDiagram"
        operation="diagrams_sync_diagram_to_model"
        class="sync-btn"
        data-testid="diagram-sync"
        @click="emit('sync')"
      >
        Sync to model
      </PermittedButton>
      <PermittedButton
        :operation="writes.deleteDiagram"
        class="delete-btn"
        data-testid="diagram-delete"
        @click="emit('delete')"
      >
        Delete{{ writes.upstream ? ' ⚠' : '' }}
      </PermittedButton>
    </template>
    <DiagramAutoLayoutDialog
      v-if="layingOut && !editing"
      :detail="detail"
      @close="layingOut = false"
      @laid-out="laidOut"
    />
  </div>
  <!-- Edited on its canvas, but the body was written by hand: why neither Edit is here (CC-L4). -->
  <DiagramCanvasWithheldNotice v-if="laysOutAutomatically && !editsOnCanvas" />
</template>

<style scoped>
.page-hdr { display: flex; align-items: center; gap: 12px; margin-bottom: 12px; }
.back { font-size: 13px; color: var(--muted); } .back:hover { color: var(--text-2); text-decoration: none; }
.pg-title { font-size: 20px; font-weight: 700; flex: 1; margin: 0; min-width: 0; overflow-wrap: anywhere; }
.promote-btn {
  padding: 5px 16px; background: var(--warn-soft); border: 1px solid var(--warn-border); border-radius: 6px;
  font-size: 13px; font-weight: 500; color: var(--warn-text); text-decoration: none; flex-shrink: 0;
}
.promote-btn:hover { background: var(--warn-border); text-decoration: none; }
.edit-btn { padding: 5px 16px; background: var(--soft); border: 1px solid var(--border-strong); border-radius: 6px; font-size: 13px; font-weight: 500; color: var(--text-2); text-decoration: none; flex-shrink: 0; } .edit-btn:hover { background: var(--border); }
.edit-btn { cursor: pointer; }
.edit-btn:disabled { color: var(--faint); cursor: not-allowed; } .edit-btn:disabled:hover { background: var(--soft); }
.done-btn {
  padding: 5px 16px; background: var(--accent-soft); border: 1px solid var(--accent); border-radius: 6px;
  font-size: 13px; font-weight: 600; color: var(--accent-strong); cursor: pointer; flex-shrink: 0;
}
.done-btn:hover { background: var(--accent-border); }
.done-btn kbd {
  font: 10px ui-monospace, monospace; padding: 0 4px; margin-left: 4px; border: 1px solid var(--border-strong);
  border-bottom-width: 2px; border-radius: 3px; background: var(--surface); font-weight: 400;
}
.sync-btn { padding: 5px 16px; background: var(--accent-soft); border: 1px solid var(--accent-border); border-radius: 6px; font-size: 13px; font-weight: 600; color: var(--accent-strong); cursor: pointer; flex-shrink: 0; }
.sync-btn:hover { background: var(--type-soft); }
.delete-btn { padding: 5px 16px; background: var(--danger-soft); border: 1px solid var(--danger-border); border-radius: 6px; font-size: 13px; font-weight: 600; color: var(--danger-strong); cursor: pointer; flex-shrink: 0; }
.delete-btn:hover { background: var(--danger-soft); }
.promote-btn { cursor: pointer; }
.promote-btn:disabled, .sync-btn:disabled, .delete-btn:disabled {
  background: var(--soft); border-color: var(--border); color: var(--faint); cursor: not-allowed;
}
</style>
