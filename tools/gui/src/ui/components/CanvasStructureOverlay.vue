<script setup lang="ts">
/**
 * What a structure canvas draws over its picture (canvas stage 4): the selection's outlines, and while a part is
 * dragged the marks the drag means — a ghost arrow or a slot marker, the target outlined, a zone shaded, the part
 * being moved dimmed — and the short line that says where a step put the selection or why a key did nothing.
 *
 * Separate from ArchiMate's guides and cues (`canvas/CanvasGuides.vue`, `CanvasGestureCues.vue`), which are drawn in
 * that canvas's own layout geometry; these are boxes and axis-aligned lines in the picture's units. Names no type.
 */
import type { PictureBox, PicturePlace } from '../../domain/canvasPicture'
import type { GestureMark } from '../lib/structureCanvases'

defineProps<{
  outlines: readonly PicturePlace[]
  marks: readonly GestureMark[]
  said: string | null
  /** Where a box of the picture sits within the stage, as a style. */
  frame: (box: PictureBox, pad: number) => Readonly<Record<string, string>>
  sayAt: Readonly<Record<string, string>>
}>()

/** An axis-aligned line as the box it spans, at least one unit across. */
const lineBox = (line: { x1: number; y1: number; x2: number; y2: number }): PictureBox => ({
  x: Math.min(line.x1, line.x2), y: Math.min(line.y1, line.y2),
  width: Math.max(1, Math.abs(line.x2 - line.x1)), height: Math.max(1, Math.abs(line.y2 - line.y1)),
})
</script>

<template>
  <span
    v-for="(outline, index) in outlines"
    :key="`${outline.node}-${index}`"
    class="selected"
    :style="frame(outline.box, 3)"
    data-testid="canvas-selected"
    :data-node="outline.node"
  />
  <span
    v-for="(mark, index) in marks"
    :key="`mark-${index}`"
    class="mark"
    :class="mark.tone"
    :style="'line' in mark ? frame(lineBox(mark.line), 0) : frame(mark.box, 2)"
    data-testid="canvas-gesture-mark"
    :data-tone="mark.tone"
  />
  <span
    v-if="said"
    class="said"
    :style="sayAt"
    role="status"
    data-testid="canvas-said"
  >{{ said }}</span>
</template>

<style scoped>
.selected { position: absolute; border: 2px solid var(--accent, #2563eb); border-radius: 4px; pointer-events: none; }
.mark { position: absolute; pointer-events: none; box-sizing: border-box; }
.mark.ghost { border-top: 2px solid var(--accent, #2563eb); }
.mark.slot { border-top: 2px dashed var(--accent, #2563eb); border-left: 2px dashed var(--accent, #2563eb); }
.mark.target { border: 2px solid var(--ok, #16a34a); border-radius: 4px; }
.mark.zone { background: color-mix(in srgb, var(--accent, #2563eb) 7%, transparent); }
.mark.dim { background: color-mix(in srgb, var(--surface, #fff) 60%, transparent); }
.said { position: absolute; z-index: 15; max-width: 360px; padding: 2px 7px; border-radius: 4px;
  background: var(--text, #111); color: var(--surface, #fff); font-size: 11.5px; pointer-events: none; }
</style>
