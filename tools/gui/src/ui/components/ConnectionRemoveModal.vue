<script setup lang="ts">
/**
 * Delete-a-relation confirmation. Deleting a relation from the model takes it out of every diagram
 * that draws it, in the same write, so the dialog first asks the deletion itself, as a dry run, which
 * diagrams it would redraw and names them; a diagram laid out by hand refuses the deletion, and the
 * refusal is shown with nothing to confirm. The enterprise repository's relation is removed in place by
 * the admin write, which redraws nothing: there the diagrams that refer to it are listed as before.
 * Fully self-contained — injects the model service, owns its own query/mutation state; the parent calls
 * the exposed `requestRemove(connection)` and listens for `removed`.
 */
import { computed, inject, ref } from 'vue'
import { Exit } from 'effect'
import { modelServiceKey } from '../keys'
import type { ConnectionRemoval, ConnectionRowView, DiagramRefs } from '../../domain'
import type { RepoError } from '../../ports/ModelRepository'
import { useQuery } from '../composables/useQuery'
import { useMutation } from '../composables/useMutation'

/** The relation is the enterprise repository's: it is removed in place, by the admin write. */
const props = defineProps<{ enterprise?: boolean }>()
const emit = defineEmits<{ removed: [] }>()

const svc = inject(modelServiceKey)!

const removingConn = ref<ConnectionRowView | null>(null)
const previewQuery = useQuery<ConnectionRemoval, RepoError>()
const diagramRefsQuery = useQuery<DiagramRefs, RepoError>()
// `void`: success is the absence of an error. A committed deletion that redrew diagrams answers them,
// which the preview has already shown.
const removeMutation = useMutation<void, RepoError>()

const checking = computed(() => previewQuery.loading.value || diagramRefsQuery.loading.value)
const refusal = computed(() => previewQuery.errorMessage.value)
const removeError = computed(() => removeMutation.errorMessage.value)
const redrawn = computed(() => previewQuery.data.value?.redrawn_diagrams ?? [])
const referring = computed(() => diagramRefsQuery.data.value ?? [])

const requestRemove = (c: ConnectionRowView) => {
  removingConn.value = c
  removeMutation.reset()
  previewQuery.reset()
  diagramRefsQuery.reset()
  if (props.enterprise) diagramRefsQuery.run(svc.getDiagramRefs(c.source, c.target))
  else previewQuery.run(svc.previewRemoveConnection(c.artifact_id))
}
defineExpose({ requestRemove })

const cancel = () => {
  removingConn.value = null
  previewQuery.reset()
  diagramRefsQuery.reset()
}

const confirmRemove = () => {
  if (!removingConn.value) return
  const c = removingConn.value
  const removeFn = props.enterprise ? svc.adminRemoveConnection : svc.removeConnection
  void removeMutation.run(removeFn(c.artifact_id)).then((exit) => Exit.match(exit, {
    onSuccess: () => { removingConn.value = null; emit('removed') },
    onFailure: () => {},
  }))
}
</script>

<template>
  <div
    v-if="removingConn"
    class="modal-overlay"
    @click.self="cancel"
  >
    <div class="modal">
      <h3 class="modal-title">
        Delete relation from the model?
      </h3>
      <p class="modal-desc">
        <strong>{{ removingConn.conn_type.replace('archimate-', '') }}</strong>
        {{ removingConn.source }} → {{ removingConn.target }}
      </p>
      <div
        v-if="checking"
        class="state-msg"
      >
        Checking which diagrams draw it...
      </div>
      <div
        v-else-if="refusal"
        class="state-msg state-msg--error"
        data-testid="connection-remove-refusal"
      >
        {{ refusal }}
      </div>
      <template v-else-if="redrawn.length">
        <p class="modal-warn">
          It is also taken out of {{ redrawn.length }} diagram(s) that draw it; their elements stay:
        </p>
        <ul
          class="diagram-ref-list"
          data-testid="connection-remove-redrawn"
        >
          <li
            v-for="d in redrawn"
            :key="d.artifact_id"
          >
            {{ d.name }}
          </li>
        </ul>
      </template>
      <template v-else-if="referring.length">
        <p class="modal-warn">
          This connection is referenced in {{ referring.length }} diagram(s):
        </p>
        <ul class="diagram-ref-list">
          <li
            v-for="d in referring"
            :key="d.artifact_id"
          >
            {{ d.name }}
          </li>
        </ul>
        <p class="modal-warn">
          Those diagram references will become dangling.
        </p>
      </template>
      <div
        v-if="removeError"
        class="state-msg state-msg--error"
      >
        {{ removeError }}
      </div>
      <div class="modal-actions">
        <button
          class="modal-btn modal-btn--cancel"
          @click="cancel"
        >
          Cancel
        </button>
        <button
          class="modal-btn modal-btn--danger"
          :disabled="removeMutation.running.value || checking || refusal !== null"
          @click="confirmRemove"
        >
          Delete from model
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.state-msg { color: var(--muted); padding: 4px 0; font-size: 13px; }
.state-msg--error { color: var(--danger); }
.modal-overlay {
  position: fixed; inset: 0; background: rgba(0,0,0,.4); z-index: 100;
  display: flex; align-items: center; justify-content: center;
}
.modal {
  background: var(--surface); border-radius: 10px; padding: 24px; max-width: 480px;
  width: 90%; box-shadow: 0 8px 24px rgba(0,0,0,.2);
}
.modal-title { font-size: 16px; font-weight: 600; margin-bottom: 8px; }
.modal-desc { font-size: 13px; color: var(--text-2); margin-bottom: 12px; word-break: break-all; }
.modal-warn { font-size: 13px; color: var(--warn-text); margin-bottom: 8px; }
.diagram-ref-list { list-style: disc; padding-left: 20px; font-size: 13px; margin-bottom: 12px; }
.modal-actions { display: flex; gap: 8px; justify-content: flex-end; margin-top: 16px; }
.modal-btn {
  padding: 8px 16px; border-radius: 6px; font-size: 13px; font-weight: 500;
  cursor: pointer; border: none;
}
.modal-btn--cancel { background: var(--soft); color: var(--text-2); }
.modal-btn--cancel:hover { background: var(--border); }
.modal-btn--danger { background: var(--danger); color: var(--on-accent); }
.modal-btn--danger:hover:not(:disabled) { background: var(--danger-strong); }
.modal-btn--danger:disabled { opacity: 0.5; cursor: not-allowed; }
</style>
