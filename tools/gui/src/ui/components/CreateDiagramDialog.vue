<script setup lang="ts">
/**
 * The create form in a dialog over a canvas. Creating does not leave the canvas, whose session may hold edits not
 * yet saved: the dialog then names the diagram it made and links to its page, which opens in a new tab.
 */
import { nextTick, onMounted, ref } from 'vue'
import DiagramCreateForm from './DiagramCreateForm.vue'
import { diagramDetailRoute } from '../router/artifactRoutes'
import { useOverlayHost } from '../composables/useOverlayHost'

defineProps<{ initialType?: string; seed: readonly string[] }>()
const emit = defineEmits<{ close: [] }>()
const created = ref<string | null>(null)
const dialog = ref<HTMLElement | null>(null)
onMounted(() => { void nextTick(() => dialog.value?.focus()) })
/** Opened over the canvas while it has the screen, where the body would not be painted. */
const overlayHost = useOverlayHost()
</script>

<template>
  <Teleport :to="overlayHost">
    <div
      class="new-diagram-back"
      @pointerdown.self="emit('close')"
    >
      <div
        ref="dialog"
        class="new-diagram"
        role="dialog"
        aria-modal="true"
        aria-label="New diagram"
        tabindex="-1"
        data-testid="new-diagram-dialog"
        @keydown.esc.stop.prevent="emit('close')"
      >
        <header class="new-diagram__head">
          <h3>New diagram</h3>
          <button
            type="button"
            class="new-diagram__close"
            aria-label="Close"
            @click="emit('close')"
          >
            ×
          </button>
        </header>
        <p
          v-if="created"
          class="new-diagram__made"
          role="status"
          data-testid="new-diagram-created"
        >
          The diagram is created.
          <RouterLink
            :to="diagramDetailRoute(created)"
            target="_blank"
            rel="noopener"
          >
            Open it in a new tab
          </RouterLink>
          <button
            type="button"
            class="new-diagram__done"
            @click="emit('close')"
          >
            Back to the canvas
          </button>
        </p>
        <DiagramCreateForm
          v-else
          :initial-type="initialType"
          :seed="seed"
          @created="created = $event"
        />
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.new-diagram-back {
  position: fixed; inset: 0; z-index: 120; display: flex; justify-content: center; align-items: flex-start;
  padding: 32px 16px; overflow: auto; background: var(--overlay);
}
.new-diagram {
  width: min(1200px, 100%); padding: 16px 20px 20px; border-radius: 10px; background: var(--bg);
  color: var(--text); border: 1px solid var(--border-strong); box-shadow: var(--shadow); outline: none;
}
.new-diagram__head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 12px; }
.new-diagram__head h3 { margin: 0; font-size: 16px; }
.new-diagram__close {
  border: none; background: none; font-size: 20px; line-height: 1; cursor: pointer; color: var(--muted);
}
.new-diagram__made { display: flex; align-items: center; gap: 12px; margin: 8px 0 4px; font-size: 14px; }
.new-diagram__done {
  padding: 6px 14px; border-radius: 6px; border: 1px solid var(--border-strong); background: var(--surface);
  cursor: pointer; font-size: 13px;
}
</style>
