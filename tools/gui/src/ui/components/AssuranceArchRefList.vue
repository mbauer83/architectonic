<script setup lang="ts">
/**
 * A node's references into the architecture model: each links to its element, can be removed, and
 * can start a re-targeting, which moves every reference to that element, on whichever node, to another
 * element. A re-targeting is previewed before it is applied, and the preview is the confirmation.
 */
import { apiUrl } from '../../adapters/http/apiAddress'
import { ref } from 'vue'
import { RouterLink } from 'vue-router'
import { entityDetailRoute } from '../router/artifactRoutes'
import {
  parseRetargeted,
  referenceKey,
  refusalMessage,
  removalPath,
  retargetBody,
  retargetSummary,
  type ArchRef,
  type RetargetOutcome,
} from './AssuranceArchRefList.helpers'

const props = defineProps<{ nodeId: string; refs: ArchRef[] }>()
const emit = defineEmits<{ changed: [] }>()

const busy = ref(false)
const error = ref<string | null>(null)
const moving = ref<ArchRef | null>(null)
const target = ref('')
const preview = ref<RetargetOutcome | null>(null)
const result = ref<string | null>(null)

async function refused(resp: Response): Promise<string> {
  return refusalMessage(resp.status, await resp.json().catch(() => ({})))
}

async function remove(reference: ArchRef) {
  if (busy.value) return
  busy.value = true
  error.value = null
  result.value = null
  try {
    const resp = await fetch(apiUrl(removalPath(props.nodeId, reference)), { method: 'DELETE' })
    if (resp.ok) emit('changed')
    else error.value = await refused(resp)
  } catch (e) {
    error.value = String(e)
  } finally {
    busy.value = false
  }
}

function startMoving(reference: ArchRef) {
  moving.value = reference
  target.value = ''
  preview.value = null
  error.value = null
  result.value = null
}

function cancelMoving() {
  moving.value = null
  preview.value = null
}

async function retarget(dryRun: boolean) {
  if (busy.value || moving.value === null || !target.value.trim()) return
  busy.value = true
  error.value = null
  try {
    const resp = await fetch(apiUrl('/api/assurance/arch-refs/retarget'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(retargetBody(moving.value.arch_artifact_id, target.value, dryRun)),
    })
    if (!resp.ok) { error.value = await refused(resp); preview.value = null; return }
    const outcome = parseRetargeted(await resp.json() as Parameters<typeof parseRetargeted>[0])
    if (dryRun) { preview.value = outcome; return }
    result.value = retargetSummary(outcome)
    cancelMoving()
    emit('changed')
  } catch (e) {
    error.value = String(e)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div
    v-if="refs.length > 0 || result"
    class="detail-section"
  >
    <div class="section-label">
      Architecture references
    </div>
    <ul class="ref-list">
      <li
        v-for="archRef in refs"
        :key="referenceKey(archRef)"
        class="ref-item"
      >
        <RouterLink
          :to="entityDetailRoute(archRef.arch_artifact_id)"
          class="ref-link"
        >
          <span class="ref-icon">↗</span>
          <span class="ref-id">{{ archRef.arch_artifact_id }}</span>
        </RouterLink>
        <span class="ref-rel">{{ archRef.ref_type }}</span>
        <button
          class="ref-btn ref-move-btn"
          type="button"
          title="Move every reference to this element to another element"
          :disabled="busy"
          @click="startMoving(archRef)"
        >
          Re-target…
        </button>
        <button
          class="ref-btn ref-remove-btn"
          type="button"
          title="Remove this reference"
          :aria-label="`Remove the ${archRef.ref_type} reference to ${archRef.arch_artifact_id}`"
          :disabled="busy"
          @click="remove(archRef)"
        >
          ×
        </button>
      </li>
    </ul>
    <form
      v-if="moving"
      class="ref-move"
      @submit.prevent="retarget(true)"
    >
      <p class="ref-move-text">
        Move every assurance reference to <code>{{ moving.arch_artifact_id }}</code>, on whichever
        node holds one, to the element that replaced it.
      </p>
      <input
        v-model="target"
        class="ref-move-input"
        name="target"
        placeholder="Id of the element to move them to"
        aria-label="Id of the element to move the references to"
        @input="preview = null"
      >
      <p
        v-if="preview"
        class="ref-move-preview"
      >
        {{ retargetSummary(preview) }}
        <span v-if="preview.visibilityLimited">
          A reference on a record above your clearance stays where it is.
        </span>
      </p>
      <div class="ref-move-actions">
        <button
          class="ref-btn"
          type="button"
          :disabled="busy"
          @click="cancelMoving"
        >
          Cancel
        </button>
        <button
          v-if="!preview"
          class="ref-btn"
          type="submit"
          :disabled="busy || !target.trim()"
        >
          Preview
        </button>
        <button
          v-else
          class="ref-btn ref-move-confirm"
          type="button"
          :disabled="busy || preview.moved + preview.alreadyHeld === 0"
          @click="retarget(false)"
        >
          Move references
        </button>
      </div>
    </form>
    <p
      v-if="result"
      class="ref-move-preview"
      role="status"
    >
      {{ result }}
    </p>
    <p
      v-if="error"
      class="ref-error"
      role="alert"
    >
      {{ error }}
    </p>
  </div>
</template>

<style scoped>
.detail-section { padding: 12px 16px; border-bottom: 1px solid var(--hair); }
.section-label {
  font-size: 11px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.06em;
  color: var(--muted); margin-bottom: 8px;
}
.ref-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 4px; }
.ref-item { display: flex; align-items: center; gap: 8px; font-size: 12px; }
.ref-link {
  display: flex; align-items: center; gap: 4px; color: var(--accent); text-decoration: none;
  font-family: monospace; font-size: 12px;
}
.ref-link:hover { text-decoration: underline; }
.ref-icon { font-size: 10px; }
.ref-id { max-width: 200px; overflow: hidden; text-overflow: ellipsis; }
.ref-rel { font-size: 11px; color: var(--faint); }
.ref-btn {
  border: 1px solid var(--hair); background: transparent; color: var(--text-2); cursor: pointer;
  font-size: 11px; border-radius: 4px; padding: 1px 6px;
}
.ref-btn:disabled { cursor: default; opacity: 0.4; }
.ref-move-btn { margin-left: auto; }
.ref-remove-btn { border: none; color: var(--faint); font-size: 13px; line-height: 1; padding: 0 4px; }
.ref-remove-btn:hover { color: var(--danger); }
.ref-move { margin-top: 8px; display: flex; flex-direction: column; gap: 6px; }
.ref-move-text, .ref-move-preview { font-size: 12px; color: var(--text-2); margin: 0; }
.ref-move-input {
  font-family: monospace; font-size: 12px; padding: 3px 6px; border: 1px solid var(--hair);
  border-radius: 4px; background: var(--canvas); color: inherit;
}
.ref-move-actions { display: flex; gap: 6px; justify-content: flex-end; }
.ref-move-confirm { border-color: var(--accent); color: var(--accent); }
.ref-error { font-size: 12px; color: var(--danger); margin: 6px 0 0; }
</style>
