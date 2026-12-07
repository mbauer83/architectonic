<script setup lang="ts">
/**
 * What a structure canvas draws over its picture (canvas stage 4): the selection's outlines, and while a part is
 * dragged the marks the drag means — a ghost arrow or a slot marker, the target outlined, a zone shaded, the part
 * being moved dimmed — and the short line that says where a step put the selection or why a key did nothing; and the
 * type's tags, a button among them doing what its menu offers where it applies ("+ case", AC-13).
 *
 * Separate from ArchiMate's guides and cues (`canvas/CanvasGuides.vue`, `CanvasGestureCues.vue`), which are drawn in
 * that canvas's own layout geometry; these are boxes and axis-aligned lines in the picture's units. Names no type.
 */
import type { PictureBox, PicturePlace } from '../../domain/canvasPicture'
import type { AddEntry } from '../../domain/partCommands'
import type { CanvasNotice, GestureMark } from '../lib/structureCanvases'
import { HANDLE_PIXELS } from './canvas/canvasDrawing'

const props = defineProps<{
  outlines: readonly PicturePlace[]
  marks: readonly GestureMark[]
  said: string | null
  /** Where a box of the picture sits within the stage, as a style. */
  frame: (box: PictureBox, pad: number) => Readonly<Record<string, string>>
  sayAt: Readonly<Record<string, string>>
  /** Where the selected part that opens another diagram is drawn: *Open ↗* sits at its top right (SQ-ref2). */
  opens: PictureBox | null
  /** The tags the type pins to its picture. */
  notices: readonly CanvasNotice[]
}>()
const emit = defineEmits<{ open: []; act: [entry: AddEntry] }>()

/** Where a notice is pinned: its point, the tag growing right and down from it. */
const pinned = (notice: CanvasNotice): Readonly<Record<string, string>> => {
  const framed = props.frame({ x: notice.x, y: notice.y, width: 0, height: 0 }, 0)
  return { left: framed['left'] ?? '0px', top: framed['top'] ?? '0px' }
}

/** The top right corner of a box, where *Open ↗* is drawn (moved left and up by its own size in the style). */
const topRight = (box: PictureBox): Readonly<Record<string, string>> => {
  const framed = props.frame(box, 0)
  return { left: `calc(${framed['left'] ?? '0px'} + ${framed['width'] ?? '0px'})`, top: framed['top'] ?? '0px' }
}

/** A resize handle centred on its point, `HANDLE_PIXELS` across on screen whatever the zoom, as ArchiMate's are. */
const handleAt = (at: { x: number; y: number }): Readonly<Record<string, string>> => {
  const framed = props.frame({ x: at.x, y: at.y, width: 0, height: 0 }, HANDLE_PIXELS / 2)
  return { left: framed['left'] ?? '0px', top: framed['top'] ?? '0px', width: `${HANDLE_PIXELS}px`,
    height: `${HANDLE_PIXELS}px` }
}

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
  <template
    v-for="(mark, index) in marks"
    :key="`mark-${index}`"
  >
    <span
      v-if="'handle' in mark"
      class="mark handle"
      :style="handleAt(mark.handle.at)"
      data-testid="canvas-gesture-mark"
      data-tone="handle"
      :data-handle="mark.handle.handle"
      :data-handle-node="mark.handle.node"
    />
    <span
      v-else
      class="mark"
      :class="mark.tone"
      :style="'line' in mark ? frame(lineBox(mark.line), 0) : frame(mark.box, 2)"
      data-testid="canvas-gesture-mark"
      :data-tone="mark.tone"
    />
  </template>
  <button
    v-if="opens"
    type="button"
    class="open-link"
    :style="topRight(opens)"
    data-testid="canvas-open-link"
    title="Open the diagram it refers to · Alt+Enter"
    @pointerdown.stop
    @click.stop="emit('open')"
  >
    Open ↗
  </button>
  <template
    v-for="(notice, index) in notices"
    :key="`notice-${index}`"
  >
    <button
      v-if="notice.tone === 'act'"
      type="button"
      class="notice act"
      :style="pinned(notice)"
      data-testid="canvas-notice-act"
      @pointerdown.stop
      @click.stop="emit('act', notice.entry)"
    >
      {{ notice.text }}
    </button>
    <span
      v-else
      class="notice"
      :class="notice.tone"
      :style="pinned(notice)"
      data-testid="canvas-notice"
    >{{ notice.text }}</span>
  </template>
  <span
    v-if="said"
    class="said"
    :style="sayAt"
    role="status"
    data-testid="canvas-said"
  >{{ said }}</span>
</template>

<style scoped>
/* A part carried by a drag is outlined as a selected part is: one look, at one contrast, for what is being handled. */
.selected, .mark.carried { position: absolute; border: 2px solid var(--accent, #2563eb); border-radius: 4px;
  pointer-events: none; }
.mark.carried { background: color-mix(in srgb, var(--accent, #2563eb) 7%, transparent); }
.mark { position: absolute; pointer-events: none; box-sizing: border-box; }
.mark.ghost { border-top: 2px solid var(--accent, #2563eb); }
.mark.slot { border-top: 2px dashed var(--accent, #2563eb); border-left: 2px dashed var(--accent, #2563eb); }
.mark.target { border: 2px solid var(--ok, #16a34a); border-radius: 4px; }
.mark.zone { background: color-mix(in srgb, var(--accent, #2563eb) 7%, transparent); }
.mark.dim { background: color-mix(in srgb, var(--surface, #fff) 60%, transparent); }
.mark.breach { border: 2px dashed #d97706; border-radius: 4px; }
.mark.handle { z-index: 17; pointer-events: auto; background: var(--surface, #fff);
  border: 1.5px solid var(--accent, #2563eb); border-radius: 1px; }
.open-link { position: absolute; z-index: 16; padding: 1px 8px; border: 1px solid var(--accent, #2563eb);
  border-radius: 5px; background: var(--surface, #fff); color: var(--accent, #2563eb); font-size: 12px; cursor: pointer;
  white-space: nowrap; transform: translate(-100%, -110%); }
.notice { position: absolute; z-index: 14; padding: 1px 6px; border-radius: 4px; font-size: 11px;
  white-space: nowrap; pointer-events: none; }
.notice.warn { background: #fef3c7; color: #92400e; border: 1px solid #f59e0b; }
.notice.act { pointer-events: auto; cursor: pointer; font-weight: 600; background: var(--surface, #fff);
  color: var(--accent, #2563eb); border: 1px solid var(--accent, #2563eb); }
.said { position: absolute; z-index: 15; max-width: 360px; padding: 2px 7px; border-radius: 4px;
  background: var(--text, #111); color: var(--surface, #fff); font-size: 11.5px; pointer-events: none; }
</style>
