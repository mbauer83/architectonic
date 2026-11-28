<script setup lang="ts">
/**
 * What follows the pointer during a drag on any canvas (owner 2026-11-27, OD-refused-drop): the dragged kind's
 * glyph and name, dimmed where it may not be dropped, and under it the short text saying why — or, for a drag that
 * says where it goes, that tag. The drag (`useShapesDrag`, `useStructureGesture`) decides; this only draws it.
 */
import type { DragPreview } from '../composables/useShapesDrag'
import CanvasKindGlyph from './CanvasKindGlyph.vue'

defineProps<{ preview: DragPreview | null }>()
</script>

<template>
  <Teleport to="body">
    <div
      v-if="preview && preview.label"
      class="drag-ghost"
      :class="{ refused: !preview.admitted }"
      :style="{ left: `${preview.x + 8}px`, top: `${preview.y + 8}px` }"
      data-testid="shapes-drag-preview"
    >
      <CanvasKindGlyph
        :type="preview.kind"
        :size="14"
      />{{ preview.label }}
    </div>
    <div
      v-if="preview?.reason"
      class="drag-reason"
      :class="{ says: preview.admitted }"
      :style="{ left: `${preview.x + 14}px`, top: `${preview.y + (preview.label ? 34 : 14)}px` }"
      data-testid="shapes-drag-reason"
    >
      {{ preview.reason }}
    </div>
  </Teleport>
</template>

<style scoped>
.drag-ghost { position: fixed; z-index: 60; display: flex; gap: 6px; align-items: center; padding: 4px 8px;
  border: 1px dashed var(--accent, #2563eb); border-radius: 6px; background: var(--surface); pointer-events: none;
  font-size: 12px; }
.drag-ghost.refused { opacity: .4; }
.drag-reason { position: fixed; z-index: 60; padding: 2px 6px; border-radius: 4px; background: var(--text, #111);
  color: var(--surface, #fff); font-size: 11.5px; pointer-events: none; }
.drag-reason.says { background: var(--accent, #2563eb); color: #fff; }
</style>
