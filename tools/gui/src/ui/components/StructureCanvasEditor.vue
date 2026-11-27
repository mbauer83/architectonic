<script setup lang="ts">
/**
 * Editing a diagram's own content on its page, for a type that declares its structure and registers a canvas
 * (canvas stages 3–4): the picture Save would write, redrawn after every step; adding at the pointer — a
 * right-click / `Menu` / `Shift`+`F10` / `N` menu offering only what fits there, a hover "+" at the nearest insertion
 * point, the optional Shapes panel whose drags drop only where the menu there would offer the kind; selecting with a
 * click (several with `Shift`/`Ctrl`), the Properties panel following the selection, naming in place, the keyboard
 * of `useStructureKeys`; one undo history and one Save. *Done* is the page header's; `Esc` leaves too.
 *
 * Names no type: the reading of the picture, the menus, the sheets and the words are the registered type canvas's.
 */
import { computed, inject, onBeforeUnmount, onMounted, ref } from 'vue'
import type { DiagramDetail } from '../../domain/schemas/diagrams'
import type { PictureBox } from '../../domain/canvasPicture'
import type { PartCommand } from '../../ports/diagramWriteBodies'
import { modelServiceKey } from '../keys'
import { useStructureEditing } from '../composables/useStructureEditing'
import { useShapesPanel } from '../composables/useShapesPanel'
import { useStructureShapesDrop } from '../composables/useStructureShapesDrop'
import { useCanvasMenus } from '../composables/useCanvasMenus'
import { useStructurePicture } from '../composables/useStructurePicture'
import { useStructureSelection } from '../composables/useStructureSelection'
import { useStructureKeys } from '../composables/useStructureKeys'
import { type CanvasMenu, type CanvasSession, type CanvasWhere, structureCanvasFor } from '../lib/structureCanvases'
import { sanitizeDiagramSvg } from '../lib/svgSanitize'
import CanvasStructureBar from './CanvasStructureBar.vue'
import CanvasShapesPanel from './CanvasShapesPanel.vue'
import CanvasFindingMarks from './CanvasFindingMarks.vue'
import CanvasPropertiesPanel from './CanvasPropertiesPanel.vue'
import CanvasLabelForm from './CanvasLabelForm.vue'
import CanvasStructurePopups from './CanvasStructurePopups.vue'
import type { ShapeGroup } from './canvasShapes'

const props = defineProps<{ detail: DiagramDetail }>()
const emit = defineEmits<{ done: []; saved: [] }>()
const svc = inject(modelServiceKey)!
const session = useStructureEditing(svc, computed(() => props.detail), () => emit('saved'))
const canvas = computed(() => structureCanvasFor(props.detail.diagram_type))
const ready = ref(false)
const stage = ref<HTMLElement | null>(null)
const panel = useShapesPanel(() => ready.value)
/** The picture as the server drew it, sanitised before it is inserted (as every diagram picture is). */
const pictureSvg = computed(() => (session.svg.value ? sanitizeDiagramSvg(session.svg.value) : null))
const picture = useStructurePicture(stage, () => canvas.value,
  () => ({ svg: pictureSvg.value, content: session.content.value }))

const context = computed((): CanvasSession | null => session.structure.value ? {
  content: session.content.value, structure: session.structure.value, findings: session.findings.value,
  mint: session.mint, labelOf: session.labelOf, declared: session.declared,
} : null)
const selection = useStructureSelection({
  canvas: () => canvas.value, session: () => context.value, reading: () => picture.reading.value,
})
/** One step; a part it creates to be named in place gets its naming once it is drawn (SQ-2). */
const step = (commands: readonly PartCommand[], names: string | null) => {
  session.apply(commands)
  if (names) selection.name(names, true)
}
const menus = useCanvasMenus(step)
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
  const where = picture.whereAt(event.clientX, event.clientY)
  if (where.place && selection.selected.value.length > 1 && selection.selected.value.includes(where.place.node)) {
    const together = keys.selectionMenu()
    if (together) return menus.show(event.clientX, event.clientY, together)
  }
  openMenuAt(event.clientX, event.clientY, where)
}
/** A click selects what is under it (`Shift`/`Ctrl` adds); on the paper it clears; on an empty picture it opens the
 * menu (SQ-1: "click to add one"). */
const onClick = (event: MouseEvent) => {
  if (empty.value) return openMenuAt(event.clientX, event.clientY, { place: null, point: null })
  const { place } = picture.whereAt(event.clientX, event.clientY)
  selection.select(place?.node ?? null, event.shiftKey || event.ctrlKey || event.metaKey)
  stage.value?.focus()
}
const empty = computed(() => session.content.value.nodes.length === 0)

const shapes = useStructureShapesDrop({
  stage, picture, canvas: () => canvas.value, session: () => context.value, menuAt,
  dropped: (entry, x, y) => (entry.follow ? menus.follow(x, y, entry.follow) : step(entry.commands, entry.names ?? null)),
})
const { drag, plus } = shapes
const clickPlus = (event: MouseEvent, point: CanvasWhere['point']) =>
  openMenuAt(event.clientX, event.clientY, { place: null, point })
const placed = (x: number, y: number) => {
  const at = picture.toStage(x, y)
  return { left: `${at.left}px`, top: `${at.top}px` }
}
const framed = (box: PictureBox) => {
  const from = picture.toStage(box.x, box.y)
  const to = picture.toStage(box.x + box.width, box.y + box.height)
  return { left: `${from.left - 3}px`, top: `${from.top - 3}px`, width: `${to.left - from.left + 6}px`,
    height: `${to.top - from.top + 6}px` }
}

/** Where a menu for the selection opens: beside it, or at the picture's centre where nothing is selected. */
const selectionPoint = () => {
  const box = selection.bounds.value
  if (box) return picture.toClient(box.x + box.width, box.y + Math.min(box.height, 40))
  const stageBox = stage.value?.getBoundingClientRect()
  return { x: stageBox ? stageBox.left + stageBox.width / 2 : 0, y: stageBox ? stageBox.top + stageBox.height / 3 : 0 }
}
/** A short line beside the selection: where a step put it, or why a key does nothing there. */
const said = ref<string | null>(null)
let unsay: ReturnType<typeof setTimeout> | undefined
const say = (text: string) => {
  said.value = text
  clearTimeout(unsay)
  unsay = setTimeout(() => { said.value = null }, 3000)
}
const sayAt = computed(() => {
  const box = selection.bounds.value
  return box ? placed(box.x, box.y + box.height + 6) : { left: '12px', top: '12px' }
})

const keys = useStructureKeys({
  canvas: () => canvas.value, session: () => context.value, selection,
  listening: () => ready.value && !menus.open.value && selection.naming.value === null,
  focused: () => document.activeElement === stage.value,
  apply: (entry) => {
    if (!entry.follow) return step(entry.commands, entry.names ?? null)
    const { x, y } = selectionPoint()
    menus.follow(x, y, entry.follow)
  },
  openMenu: (menu: CanvasMenu) => {
    const { x, y } = selectionPoint()
    menus.show(x, y, menu)
  },
  menuAtNode: (node) => menuAt({ place: selection.placeOf(node), point: null }),
  paperMenu: () => {
    const { x, y } = selectionPoint()
    openMenuAt(x, y, { place: null, point: null })
  },
  say, undo: session.undo, redo: session.redo, leave: () => leave(),
  ordered: () => !session.policy.value.movesFreely,
})

/** What is typed and chosen in place joins the step that created the part (SQ-2), or is a step of its own (`F2`). */
const named = (typed: string, chosen: string | null) => {
  const naming = selection.nameNow.value
  const joins = selection.naming.value?.joins ?? false
  selection.stopNaming()
  const commands = naming ? naming.edit(typed, chosen) : []
  if (joins) session.amend(commands)
  else session.apply(commands)
  stage.value?.focus()
}
const unnamed = () => {
  selection.stopNaming()
  stage.value?.focus()
}
/** The naming opens over the part it names, on the screen (it is a popover of the page, as the canvas's others). */
const namingAt = computed(() => {
  const node = selection.nameNow.value?.node
  const place = node ? selection.placeOf(node) : null
  if (!place) return null
  const at = picture.toClient(place.box.x, place.box.y)
  return { left: `${Math.max(8, at.x - 6)}px`, top: `${Math.max(8, at.y - 6)}px` }
})

onMounted(async () => {
  window.addEventListener('keydown', keys.onKey)
  ready.value = await session.open()
  if (!ready.value) emit('done')
})
onBeforeUnmount(() => {
  window.removeEventListener('keydown', keys.onKey)
  clearTimeout(unsay)
})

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
        aria-label="The diagram; Tab through its parts, right-click or press Menu for what may be added"
        @contextmenu="onContextMenu"
        @click="onClick"
        @pointermove="shapes.track"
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
        <span
          v-for="(outline, index) in selection.outlines.value"
          :key="`${outline.node}-${index}`"
          class="selected"
          :style="framed(outline.box)"
          data-testid="canvas-selected"
          :data-node="outline.node"
        />
        <button
          v-for="point in plus.shown.value"
          :key="point.id"
          type="button"
          class="plus"
          :class="{ target: shapes.target.value?.id === point.id }"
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
        <span
          v-if="said"
          class="said"
          :style="sayAt"
          role="status"
          data-testid="canvas-said"
        >{{ said }}</span>
      </div>
      <CanvasPropertiesPanel
        v-if="ready"
        :sheet="selection.sheet.value"
        :count="selection.selected.value.length"
        :node="selection.focus.value"
        :findings="session.findings.value"
        @apply="session.apply"
      />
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
        v-if="selection.nameNow.value && namingAt"
        :key="selection.nameNow.value.node"
        class="canvas-pop canvas-pop--form"
        :style="namingAt"
        data-testid="canvas-in-place-name"
        @keydown.esc.stop="unnamed"
      >
        <CanvasLabelForm
          :title="`Name ${selection.sheet.value?.kind ?? ''}`.trim()"
          :value="selection.nameNow.value.value"
          field="Name"
          :choices="selection.nameNow.value.choice?.values"
          :chosen="selection.nameNow.value.choice?.current"
          choice-field="Kind"
          @keep="named"
          @cancel="unnamed"
        />
      </div>
    </Teleport>
    <CanvasStructurePopups
      :open="menus.open.value"
      :preview="drag.preview.value"
      @choose="menus.choose"
      @option="menus.chooseOption"
      @confirm="menus.confirm"
      @close="menus.close"
    />
  </div>
</template>

<style src="./canvasPopover.css"></style>

<style scoped>
.structure-editor { display: flex; flex-direction: column; gap: 8px; }
.err { margin: 0; color: var(--danger, #b91c1c); }
.body { display: flex; gap: 10px; align-items: stretch; }
.picture { position: relative; flex: 1; min-height: 420px; overflow: auto; border: 1px solid var(--border);
  border-radius: 8px; background: var(--surface); }
.picture:focus-visible { outline: 2px solid var(--accent, #2563eb); outline-offset: -2px; }
.picture.admits { outline: 2px dashed var(--ok, #16a34a); outline-offset: -4px; }
.picture.drawing .svg-wrap { opacity: .7; }
.svg-wrap { display: inline-block; padding: 8px; }
.svg-wrap :deep(svg) { display: block; max-width: none; }
.empty { position: absolute; inset: 40% 0 auto; margin: 0; text-align: center; color: var(--text-muted); }
.selected { position: absolute; border: 2px solid var(--accent, #2563eb); border-radius: 4px; pointer-events: none; }
.plus { position: absolute; width: 18px; height: 18px; margin: -9px 0 0 -9px; padding: 0; border: none;
  border-radius: 50%; background: var(--accent, #2563eb); color: #fff; font: 700 14px/18px sans-serif;
  cursor: pointer; box-shadow: 0 1px 3px rgba(0, 0, 0, .3); }
.plus.target { outline: 2px dashed var(--ok, #16a34a); outline-offset: 3px; }
.said { position: absolute; z-index: 15; max-width: 360px; padding: 2px 7px; border-radius: 4px;
  background: var(--text, #111); color: var(--surface, #fff); font-size: 11.5px; pointer-events: none; }
.hint { margin: 0; color: var(--text-muted); font-size: 12px; }
</style>
