<script setup lang="ts">
/**
 * A step refused because something elsewhere depends on what it takes (CC-B12, sketch 00·6 `00-06-refuse`, 01·8
 * `01-08-other`): "‹X› cannot be deleted", a red box saying what blocks it, each place a link that opens its diagram in
 * a new tab — so the session is never left, and nothing unsaved is lost (OD-ref) — the alternative, and Close, which
 * holds the focus; `Esc` closes. Names no type.
 */
import { nextTick, onMounted, ref } from 'vue'
import type { BlockedStep } from '../../domain/canvasMenu'
import { diagramPath } from '../composables/useStructureLinkOpening'

defineProps<{ blocked: BlockedStep }>()
const emit = defineEmits<{ close: [] }>()
const close = ref<HTMLButtonElement | null>(null)

onMounted(async () => {
  await nextTick()
  close.value?.focus()
})
const key = (event: KeyboardEvent) => {
  if (event.key !== 'Escape') return
  event.stopPropagation()
  emit('close')
}
</script>

<template>
  <div
    class="blocked"
    role="alertdialog"
    :aria-label="blocked.title"
    data-testid="canvas-blocked-step"
    @keydown="key"
  >
    <h3>{{ blocked.title }}</h3>
    <p class="blocked__reason">
      {{ blocked.reason }}
    </p>
    <ul>
      <li
        v-for="place in blocked.places"
        :key="place.diagram.id + place.detail"
      >
        <a
          :href="diagramPath(place.diagram.id)"
          target="_blank"
          rel="noopener"
          data-testid="blocked-place"
        >{{ place.diagram.name }}</a> — {{ place.detail }}
      </li>
    </ul>
    <p>{{ blocked.alternative }}</p>
    <div class="blocked__row">
      <button
        ref="close"
        type="button"
        @click="emit('close')"
      >
        Close
      </button>
    </div>
  </div>
</template>

<style scoped>
.blocked { width: 440px; max-width: calc(100vw - 32px); padding: 14px 16px; border: 1px solid var(--border);
  border-radius: 10px; background: var(--surface); box-shadow: 0 12px 32px rgba(0, 0, 0, .2); font-size: 13px; }
.blocked h3 { margin: 0 0 8px; font-size: 15px; }
.blocked p { margin: 0 0 6px; }
.blocked__reason { padding: 8px 10px; border: 1px solid var(--danger, #b91c1c); border-radius: 6px;
  background: var(--danger-soft, rgba(185, 28, 28, .06)); color: var(--danger, #b91c1c); }
.blocked ul { margin: 0 0 8px; padding-left: 18px; max-height: 180px; overflow-y: auto; }
.blocked a { font-style: italic; color: var(--accent, #2563eb); }
.blocked__row { display: flex; justify-content: flex-end; margin-top: 10px; }
.blocked__row button { padding: 5px 12px; border: 1px solid var(--border); border-radius: 6px; background: none;
  color: inherit; font: inherit; cursor: pointer; }
</style>
