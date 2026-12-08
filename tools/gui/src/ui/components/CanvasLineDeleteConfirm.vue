<script setup lang="ts">
/**
 * Deleting a relation from the model on the canvas asks first (B201, owner's rule of 2026-12-08). The
 * deletion takes it out of every diagram that draws it in the same write, so the question names the other
 * diagrams, read from the deletion itself as a dry run; a diagram laid out by hand that would keep drawing
 * it refuses the deletion, and the refusal is shown with nothing to confirm. Removing the line from this
 * diagram only is offered instead. Cancel holds the focus, so Enter on arrival deletes nothing.
 */
import { computed, inject, onMounted } from 'vue'
import { modelServiceKey } from '../keys'
import type { ConnectionRemoval } from '../../domain'
import type { RepoError } from '../../ports/ModelRepository'
import { stableEntityId } from '../../domain/artifactId'
import { useQuery } from '../composables/useQuery'

const props = defineProps<{
  /** The relation, by its id, and the sentence that names it. */
  relation: { readonly artifact_id: string; readonly sentence: string }
  /** The diagram being edited: it draws the relation too, and is not one of the others. */
  diagramId: string | null
}>()
const emit = defineEmits<{ confirm: []; remove: []; cancel: [] }>()
const svc = inject(modelServiceKey)!

const preview = useQuery<ConnectionRemoval, RepoError>()
onMounted(() => preview.run(svc.previewRemoveConnection(props.relation.artifact_id)))
const here = computed(() => (props.diagramId === null ? null : stableEntityId(props.diagramId)))
const others = computed(() => (preview.data.value?.redrawn_diagrams ?? [])
  .filter((one) => stableEntityId(one.artifact_id) !== here.value))
const refusal = computed(() => preview.errorMessage.value)
const ready = computed(() => preview.data.value !== null && refusal.value === null)
</script>

<template>
  <div class="cp-form line-delete">
    <h3 class="cp-title">
      Delete {{ relation.sentence }} from the model at Save?
    </h3>
    <p
      v-if="preview.loading.value"
      class="cp-note"
    >
      Checking which diagrams draw it…
    </p>
    <p
      v-else-if="refusal"
      class="cp-alert"
      role="alert"
      data-testid="line-delete-refusal"
    >
      {{ refusal }}
    </p>
    <template v-else-if="ready">
      <p
        class="cp-note"
        data-testid="line-delete-diagrams"
      >
        {{ others.length ? 'It is also taken out of these diagrams; their elements stay:'
          : 'No other diagram draws it.' }}
      </p>
      <ul
        v-if="others.length"
        class="cp-list"
      >
        <li
          v-for="one in others"
          :key="one.artifact_id"
        >
          {{ one.name }}
        </li>
      </ul>
    </template>
    <p class="cp-note">
      It joins this edit session; until Save, Undo brings it back.
    </p>
    <div class="cp-row-end">
      <button
        type="button"
        class="cp-btn"
        data-autofocus
        @click="emit('cancel')"
      >
        Cancel
      </button>
      <button
        type="button"
        class="cp-btn"
        @click="emit('remove')"
      >
        Remove from diagram instead
      </button>
      <button
        type="button"
        class="cp-btn cp-btn--danger"
        :disabled="!ready"
        @click="emit('confirm')"
      >
        Delete from model
      </button>
    </div>
  </div>
</template>

<style scoped>
/* Opened from the line's menu, whose surface fits a menu: held to the width a confirmation has (`canvas-pop--dialog`). */
.line-delete { width: 480px; max-width: 100%; }
</style>
