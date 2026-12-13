<script setup lang="ts">
/**
 * What follows the pointer during a drag on any canvas (owner 2026-11-27, OD-refused-drop): the dragged kind as a
 * shape centred under the pointer — its glyph in the corner and its name inside — dimmed where it may not be
 * dropped, and under it the short text saying why — or, for a drag that says where it goes, that tag. The drag
 * (`useShapesDrag`, `useStructureGesture`) decides; this only draws it.
 *
 * Drawn where the canvas's other overlays are (`useOverlayHost`): teleported to the page's body, it was not
 * painted at all while the canvas filled the screen.
 */
import type { DragPreview } from '../composables/useShapesDrag'
import { useOverlayHost } from '../composables/useOverlayHost'
import CanvasKindGlyph from './CanvasKindGlyph.vue'

defineProps<{ preview: DragPreview | null }>()
const overlayHost = useOverlayHost()

/** The shape's size on screen: about an element's at the scale a diagram opens at. */
const WIDTH = 120
const HEIGHT = 52
</script>

<template>
  <Teleport :to="overlayHost">
    <div
      v-if="preview && preview.label"
      class="drag-ghost"
      :class="{ refused: !preview.admitted }"
      :style="{
        left: `${preview.x - WIDTH / 2}px`, top: `${preview.y - HEIGHT / 2}px`,
        width: `${WIDTH}px`, height: `${HEIGHT}px`,
      }"
      data-testid="shapes-drag-preview"
    >
      <CanvasKindGlyph
        class="drag-ghost__glyph"
        :type="preview.kind"
        :size="14"
      />{{ preview.label }}
    </div>
    <div
      v-if="preview?.reason"
      class="drag-reason"
      :class="{ says: preview.admitted }"
      :style="{ left: `${preview.x + 14}px`, top: `${preview.y + (preview.label ? HEIGHT / 2 + 8 : 14)}px` }"
      data-testid="shapes-drag-reason"
    >
      {{ preview.reason }}
    </div>
  </Teleport>
</template>

<style scoped>
.drag-ghost { position: fixed; z-index: 60; display: flex; align-items: center; justify-content: center;
  box-sizing: border-box; padding: 4px 18px; border: 1.5px dashed var(--accent, #2563eb); border-radius: 6px;
  background: color-mix(in srgb, var(--surface) 85%, transparent); pointer-events: none; font-size: 12px;
  text-align: center; }
.drag-ghost__glyph { position: absolute; top: 4px; right: 4px; }
.drag-ghost.refused { opacity: .4; }
.drag-reason { position: fixed; z-index: 60; padding: 2px 6px; border-radius: 4px; background: var(--text, #111);
  color: var(--surface, #fff); font-size: 11.5px; pointer-events: none; }
.drag-reason.says { background: var(--accent, #2563eb); color: #fff; }
</style>
