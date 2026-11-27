<script setup lang="ts">
/**
 * Editing a diagram's own content on its page, for a type that declares its structure and registers a canvas
 * (canvas stages 3–4): the picture Save would write, redrawn after every step; adding at the pointer — a
 * right-click / `Menu` / `Shift`+`F10` / `N` menu offering only what fits there, a hover "+" at the nearest insertion
 * point, the optional Shapes panel whose drags drop only where the menu there would offer the kind; one undo history
 * and one Save. *Done* is the page header's; `Esc` leaves too.
 *
 * Names no type: the reading of the picture, the menus and the words are the registered type canvas's.
 */
import { computed, inject, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { DiagramDetail } from '../../domain/schemas/diagrams'
import type { AddEntry } from '../../domain/partCommands'
import { modelServiceKey } from '../keys'
import { useStructureEditing } from '../composables/useStructureEditing'
import { useShapesDrag } from '../composables/useShapesDrag'
import { useShapesPanel } from '../composables/useShapesPanel'
import { useInsertionPlus } from '../composables/useInsertionPlus'
import { useCanvasMenus } from '../composables/useCanvasMenus'
import { useStructurePicture } from '../composables/useStructurePicture'
import { type CanvasSession, type CanvasWhere, structureCanvasFor } from '../lib/structureCanvases'
import { isTypingIn } from '../lib/keyboardScheme'
import { sanitizeDiagramSvg } from '../lib/svgSanitize'
import CanvasAddMenu from './CanvasAddMenu.vue'
import CanvasStructureBar from './CanvasStructureBar.vue'
import CanvasShapesPanel from './CanvasShapesPanel.vue'
import CanvasTypeChooser from './CanvasTypeChooser.vue'
import CanvasCountedDeletion from './CanvasCountedDeletion.vue'
import CanvasFindingMarks from './CanvasFindingMarks.vue'
import type { ShapeGroup } from './canvasShapes'
import CanvasKindGlyph from './CanvasKindGlyph.vue'

const props = defineProps<{ detail: DiagramDetail }>()
const emit = defineEmits<{ done: []; saved: [] }>()
const svc = inject(modelServiceKey)!
const session = useStructureEditing(svc, computed(() => props.detail), () => emit('saved'))
const canvas = computed(() => structureCanvasFor(props.detail.diagram_type))
const ready = ref(false)
const stage = ref<HTMLElement | null>(null)
const panel = useShapesPanel(() => ready.value)
const menus = useCanvasMenus(session.apply)
/** The picture as the server drew it, sanitised before it is inserted (as every diagram picture is). */
const pictureSvg = computed(() => (session.svg.value ? sanitizeDiagramSvg(session.svg.value) : null))
const picture = useStructurePicture(stage, () => canvas.value,
  () => ({ svg: pictureSvg.value, content: session.content.value }))

const context = computed((): CanvasSession | null => session.structure.value ? {
  content: session.content.value, structure: session.structure.value, findings: session.findings.value,
  mint: session.mint, labelOf: session.labelOf,
} : null)
const menuAt = (where: CanvasWhere) =>
  (canvas.value && context.value ? canvas.value.menuAt(where, context.value) : null)

const groups = computed((): readonly ShapeGroup[] => (canvas.value?.shapeGroups(session.shapes.value) ?? [])
  .map((group) => ({ ...group, kinds: group.kinds.map((kind) => ({ kind, label: session.labelOf(kind) })) })))

const openMenuAt = (clientX: number, clientY: number, where: CanvasWhere) => {
  const menu = menuAt(where)
  if (menu) menus.show(clientX, clientY, menu)
}
const onContextMenu = (event: MouseEvent) => {
  event.preventDefault()
  openMenuAt(event.clientX, event.clientY, picture.whereAt(event.clientX, event.clientY))
}
/** On an empty picture a click opens the same menu (SQ-1: "click to add one"). */
const onClick = (event: MouseEvent) => {
  if (empty.value) openMenuAt(event.clientX, event.clientY, { place: null, point: null })
}
const empty = computed(() => session.content.value.nodes.length === 0)

const drag = useShapesDrag<{ where: CanvasWhere; entry: AddEntry }>(
  (kind, x, y) => {
    const where = dropWhere(x, y)
    const entry = where ? menuAt(where)?.entries.find((one) => one.kind === kind) : undefined
    return where && entry ? { where, entry } : null
  },
  (_kind, { entry }) => {
    if (entry.follow) menus.follow(drag.preview.value?.x ?? 0, drag.preview.value?.y ?? 0, entry.follow)
    else session.apply(entry.commands)
  },
  (kind, x, y) => (canvas.value && context.value && overPicture(x, y)
    ? canvas.value.refusal(kind, picture.whereAt(x, y), context.value) : null),
)
const plus = useInsertionPlus(() => picture.reading.value?.points ?? [], () => {
  const kind = drag.preview.value?.kind
  return drag.dragging.value && kind
    ? (point) => Boolean(menuAt({ place: null, point })?.entries.some((one) => one.kind === kind)) : null
})

/** During a Shapes drag the insertion points are the only drop targets; with none drawn yet, the paper is. */
const dropWhere = (x: number, y: number): CanvasWhere | null => {
  if (!overPicture(x, y)) return null
  const at = picture.toPicture(x, y)
  const points = picture.reading.value?.points ?? []
  if (!points.length) return { place: null, point: null }
  const point = plus.dropAt(at.x, at.y)
  return point ? { place: null, point } : null
}
const overPicture = (x: number, y: number): boolean => {
  const box = stage.value?.getBoundingClientRect()
  return Boolean(box && x >= box.left && x <= box.right && y >= box.top && y <= box.bottom)
}
const onPointerMove = (event: PointerEvent) => {
  const at = picture.toPicture(event.clientX, event.clientY)
  plus.track(at.x, at.y)
}
const clickPlus = (event: MouseEvent, point: CanvasWhere['point']) =>
  openMenuAt(event.clientX, event.clientY, { place: null, point })
const placed = (x: number, y: number) => {
  const at = picture.toStage(x, y)
  return { left: `${at.left}px`, top: `${at.top}px` }
}
const target = computed(() => drag.target.value?.where.point ?? null)

/** What is open at the pointer is kept on the screen: moved up and left by what would fall off its edges. */
const popup = ref<HTMLElement | null>(null)
const shift = ref({ x: 0, y: 0 })
watch(() => menus.open.value, async () => {
  shift.value = { x: 0, y: 0 }
  await nextTick()
  const box = popup.value?.getBoundingClientRect()
  if (box) {
    shift.value = {
      x: Math.min(0, window.innerWidth - 8 - box.right), y: Math.min(0, window.innerHeight - 8 - box.bottom),
    }
  }
})

/** `Menu`, `Shift`+`F10` and `N` open the menu at the picture's centre; `Ctrl`+`Z` / `Ctrl`+`Y` step the history. */
const onKey = (event: KeyboardEvent) => {
  if (!ready.value || isTypingIn(event.target) || menus.open.value) return
  const mod = event.ctrlKey || event.metaKey
  const opens = event.key === 'ContextMenu' || (event.shiftKey && event.key === 'F10')
    || (!mod && !event.altKey && !event.shiftKey && (event.key === 'n' || event.key === 'N'))
  if (opens) {
    const box = stage.value?.getBoundingClientRect()
    openMenuAt(box ? box.left + box.width / 2 : 0, box ? box.top + box.height / 3 : 0, { place: null, point: null })
  } else if (mod && (event.key === 'z' || event.key === 'Z')) {
    if (event.shiftKey) session.redo()
    else session.undo()
  } else if (mod && (event.key === 'y' || event.key === 'Y')) session.redo()
  else if (event.key === 'Escape') leave()
  else return
  event.preventDefault()
}

onMounted(async () => {
  window.addEventListener('keydown', onKey)
  ready.value = await session.open()
  if (!ready.value) emit('done')
})
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))

/** Leaving never discards silently: with changes it asks first (owner, D15). */
const leave = () => {
  const count = session.changes.value.length
  if (count === 0 || window.confirm(`Discard ${plural(count).toLowerCase()} and leave edit mode?`)) emit('done')
}
const save = async () => {
  if (await session.save()) emit('done')
}
const plural = (count: number) => (count === 0 ? 'No changes' : `${count} change${count === 1 ? '' : 's'}`)
defineExpose({ leave })
</script>

<template>
  <div
    class="structure-editor"
    data-testid="structure-canvas-editor"
    :data-arrangement="session.policy.value.kind"
    :data-ready="ready"
  >
    <CanvasStructureBar
      :session="session"
      :panel-open="panel.open.value"
      @shapes="panel.toggle"
      @save="save"
    />
    <p
      v-if="session.error.value"
      class="err"
      role="alert"
    >
      {{ session.error.value }}
    </p>
    <div class="body">
      <CanvasShapesPanel
        v-if="panel.open.value && ready"
        :groups="groups"
        @close="panel.close"
        @press="drag.press"
      />
      <div
        ref="stage"
        class="picture"
        :class="{ admits: drag.target.value !== null, drawing: session.drawing.value }"
        data-testid="structure-canvas-picture"
        tabindex="0"
        aria-label="The diagram; right-click or press Menu for what may be added"
        @contextmenu="onContextMenu"
        @click="onClick"
        @pointermove="onPointerMove"
        @pointerleave="plus.clear"
      >
        <div
          v-if="pictureSvg"
          class="svg-wrap"
          v-html="pictureSvg"
        />
        <p
          v-if="ready && empty"
          class="empty"
        >
          This diagram is empty — right-click, or click, to add one.
        </p>
        <button
          v-for="point in plus.shown.value"
          :key="point.id"
          type="button"
          class="plus"
          :class="{ target: target?.id === point.id }"
          :style="placed(point.x, point.y)"
          :aria-label="`Add: ${point.heading}`"
          data-testid="insertion-plus"
          :data-point="point.id"
          @click.stop="clickPlus($event, point)"
        >
          +
        </button>
        <CanvasFindingMarks
          :findings="session.findings.value"
          :places="picture.reading.value?.places ?? []"
          :placed="placed"
        />
      </div>
    </div>
    <p
      v-if="canvas"
      class="hint"
      data-testid="structure-canvas-hint"
    >
      {{ canvas.hint }}
    </p>
    <Teleport to="body">
      <div
        v-if="menus.open.value"
        ref="popup"
        class="menu-at"
        :style="{ left: `${Math.max(8, menus.open.value.x + shift.x)}px`,
                  top: `${Math.max(8, menus.open.value.y + shift.y)}px` }"
      >
        <CanvasAddMenu
          v-if="'menu' in menus.open.value"
          :key="menus.open.value.menu.heading"
          :heading="menus.open.value.menu.heading"
          :entries="menus.open.value.menu.entries"
          @choose="menus.choose"
          @close="menus.close"
        />
        <CanvasTypeChooser
          v-else-if="'chooser' in menus.open.value"
          :chooser="menus.open.value.chooser"
          @choose="menus.chooseOption"
          @close="menus.close"
        />
      </div>
      <div
        v-if="menus.open.value && 'confirm' in menus.open.value"
        class="modal"
      >
        <CanvasCountedDeletion
          :confirmation="menus.open.value.confirm"
          @confirm="menus.confirm"
          @cancel="menus.close"
        />
      </div>
      <div
        v-if="drag.preview.value"
        class="drag-ghost"
        :class="{ refused: !drag.preview.value.admitted }"
        :style="{ left: `${drag.preview.value.x + 8}px`, top: `${drag.preview.value.y + 8}px` }"
        data-testid="shapes-drag-preview"
      >
        <CanvasKindGlyph
          :type="drag.preview.value.kind"
          :size="14"
        />{{ drag.preview.value.label }}
      </div>
      <div
        v-if="drag.preview.value?.reason"
        class="drag-reason"
        :style="{ left: `${drag.preview.value.x + 14}px`, top: `${drag.preview.value.y + 34}px` }"
        data-testid="shapes-drag-reason"
      >
        {{ drag.preview.value.reason }}
      </div>
    </Teleport>
  </div>
</template>

<style scoped>
.structure-editor { display: flex; flex-direction: column; gap: 8px; }
.err { margin: 0; color: var(--danger, #b91c1c); }
.body { display: flex; gap: 10px; align-items: stretch; }
.picture { position: relative; flex: 1; min-height: 420px; overflow: auto; border: 1px solid var(--border);
  border-radius: 8px; background: var(--surface); }
.picture.admits { outline: 2px dashed var(--ok, #16a34a); outline-offset: -4px; }
.picture.drawing .svg-wrap { opacity: .7; }
.svg-wrap { display: inline-block; padding: 8px; }
.svg-wrap :deep(svg) { display: block; max-width: none; }
.empty { position: absolute; inset: 40% 0 auto; margin: 0; text-align: center; color: var(--text-muted); }
.plus { position: absolute; width: 18px; height: 18px; margin: -9px 0 0 -9px; padding: 0; border: none;
  border-radius: 50%; background: var(--accent, #2563eb); color: #fff; font: 700 14px/18px sans-serif;
  cursor: pointer; box-shadow: 0 1px 3px rgba(0, 0, 0, .3); }
.plus.target { outline: 2px dashed var(--ok, #16a34a); outline-offset: 3px; }
.hint { margin: 0; color: var(--text-muted); font-size: 12px; }
.menu-at { position: fixed; z-index: 50; }
.modal { position: fixed; inset: 0; z-index: 70; display: grid; place-items: center; background: rgba(0, 0, 0, .25); }
.drag-ghost { position: fixed; z-index: 60; display: flex; gap: 6px; align-items: center; padding: 4px 8px;
  border: 1px dashed var(--accent, #2563eb); border-radius: 6px; background: var(--surface); pointer-events: none;
  font-size: 12px; }
.drag-ghost.refused { opacity: .4; }
.drag-reason { position: fixed; z-index: 60; padding: 2px 6px; border-radius: 4px; background: var(--text, #111);
  color: var(--surface, #fff); font-size: 11.5px; pointer-events: none; }
</style>
