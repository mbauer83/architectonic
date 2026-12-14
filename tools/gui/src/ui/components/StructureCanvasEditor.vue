<script setup lang="ts">
/**
 * Editing a diagram's own content on its page, for a type that declares its structure and registers a canvas
 * (canvas stages 3–4): the picture Save would write, redrawn after every step; adding at the pointer — a
 * right-click / `Menu` / `Shift`+`F10` / `N` menu offering only what fits there, a hover "+" at the nearest insertion
 * point, the optional Shapes panel whose drags drop only where the menu there would offer the kind; selecting with a
 * click (several with `Shift`/`Ctrl`), the Properties panel following the selection, naming in place, the keyboard
 * of `useStructureKeys`; one undo history and one Save. *Done* is the page header's; `Esc` leaves too. The picture fits
 * the width to begin with, and the view mode's zoom cluster enlarges it (`useCanvasZoom`); a new diagram a part
 * refers to is created at Save and opened after it (SQ-26).
 *
 * Names no type: the reading of the picture, the menus, the sheets and the words are the registered type canvas's.
 */
import { computed, inject, onBeforeUnmount, onMounted, ref } from 'vue'
import type { DiagramDetail } from '../../domain/schemas/diagrams'
import type { PartCommand } from '../../ports/diagramWriteBodies'
import type { AddEntry } from '../../domain/partCommands'
import type { LayoutStep } from '../../domain/layout/sessionLayout'
import { useStructureMarks } from '../composables/useStructureMarks'
import { modelServiceKey } from '../keys'
import { useStructureEditing } from '../composables/useStructureEditing'
import { useShapesPanel } from '../composables/useShapesPanel'
import { useStructureShapesDrop } from '../composables/useStructureShapesDrop'
import { useCanvasMenus } from '../composables/useCanvasMenus'
import { representedBy, useMenuNewDiagram } from './canvasNewDiagram'
import { useStructurePicture } from '../composables/useStructurePicture'
import { opensSelectionMenu, useStructureSelection } from '../composables/useStructureSelection'
import { useStructureKeys } from '../composables/useStructureKeys'
import { useStructureGesture } from '../composables/useStructureGesture'
import { useEditSessionExits } from '../composables/useEditSessionExits'
import { useStructureLinks } from '../composables/useStructureLinks'
import { useSaidLine } from '../composables/useSaidLine'
import { useCanvasZoom } from '../composables/useCanvasZoom'
import { useStepNotice } from '../composables/useStepNotice'
import {
  type CanvasMenu, type CanvasSession, type CanvasWhere, structureCanvasFor,
} from '../lib/structureCanvases'
import { sanitizeDiagramSvg } from '../lib/svgSanitize'
import CanvasStructureBar from './CanvasStructureBar.vue'
import CanvasShapesPanel from './CanvasShapesPanel.vue'
import CanvasFindingMarks from './CanvasFindingMarks.vue'
import CanvasPropertiesPanel from './CanvasPropertiesPanel.vue'
import CanvasNamingPopover from './CanvasNamingPopover.vue'
import CanvasStructurePopups from './CanvasStructurePopups.vue'
import CanvasStructureOverlay from './CanvasStructureOverlay.vue'
import CanvasInsertionPluses from './CanvasInsertionPluses.vue'
import type { CreateWays } from '../lib/canvasCreateHint'
import DiagramViewportControls from './DiagramViewportControls.vue'
import type { ShapeGroup } from './canvasShapes'

const props = defineProps<{ detail: DiagramDetail }>()
const emit = defineEmits<{ done: []; saved: [] }>()
const svc = inject(modelServiceKey)!
const session = useStructureEditing(svc, computed(() => props.detail), () => emit('saved'))
const canvas = computed(() => structureCanvasFor(props.detail.diagram_type))
/** Every structure canvas creates by the same openers (CC-B5): right-click, the keys at the selection, the hover
 *  "+", and the Shapes panel. */
const CREATES: CreateWays = { keys: ['N', 'Shift+F10'], plus: true, shapes: true }
const ready = ref(false)
const stage = ref<HTMLElement | null>(null)
const panel = useShapesPanel(() => ready.value)
/** The picture as the server drew it, sanitised before it is inserted (as every diagram picture is). */
const pictureSvg = computed(() => (session.svg.value ? sanitizeDiagramSvg(session.svg.value) : null))
const picture = useStructurePicture(stage, () => canvas.value,
  () => ({ svg: pictureSvg.value, content: session.content.value }), () => session.policy.value.pointsFillTheirPlace)
const zoom = useCanvasZoom(stage, () => pictureSvg.value, picture.remeasure)
const { placed, framed } = picture

const context = computed((): CanvasSession | null => session.structure.value ? {
  content: session.content.value, structure: session.structure.value, findings: session.findings.value,
  mint: session.mint, labelOf: session.labelOf, declared: session.declared, isNewDiagram: session.isNewDiagram,
  primitives: session.primitives.value, judge: session.judgeEntries, lines: session.lines.value,
} : null)
const selection = useStructureSelection({
  canvas: () => canvas.value, session: () => context.value, reading: () => picture.reading.value,
})
const notice = useStepNotice(session)
/** One step; a part it creates to be named in place gets its naming once it is drawn (SQ-2); one it says is said with
 * Undo (CC-B9). */
const step = (commands: readonly PartCommand[], names: string | null, tells: string | null = null,
  says: string | null = null, layout?: LayoutStep) => {
  session.apply(commands, says, layout)
  if (names) selection.name(names, commands.length > 0)
  if (tells) notice(tells, commands)
}
const beyond = useMenuNewDiagram(
  () => representedBy(session.content.value, selection.selected.value), () => menus.close())
const menus = useCanvasMenus(step, session.newDiagram, session.judgeEntries, beyond.offered)
const menuAt = (where: CanvasWhere) =>
  (canvas.value && context.value ? canvas.value.menuAt(where, context.value) : null)

const groups = computed((): readonly ShapeGroup[] => (canvas.value?.shapeGroups(session.shapes.value) ?? [])
  .map((group) => ({ ...group,
    kinds: group.kinds.map((kind) => ({ kind, label: group.labels?.[kind] ?? session.labelOf(kind) })) })))

const openMenuAt = (clientX: number, clientY: number, where: CanvasWhere) => {
  const menu = menuAt(where)
  if (menu) menus.show(clientX, clientY, menu)
}
const onContextMenu = (event: MouseEvent) => {
  event.preventDefault()
  const where = picture.whereAt(event.clientX, event.clientY)
  const pressed = [picture.partUnder(event.clientX, event.clientY)?.node, where.place?.node]
  if (opensSelectionMenu(selection.selected.value, pressed)) {
    const together = keys.selectionMenu()
    if (together) return menus.show(event.clientX, event.clientY, together)
  }
  openMenuAt(event.clientX, event.clientY, where)
}
/** A click selects what is under it (`Shift`/`Ctrl` adds, a part inside a node such as a card's row, DT-16); on the
 * paper it clears; on an empty picture it opens the menu (SQ-1: "click to add one"). */
const onClick = (event: MouseEvent) => {
  if (gesture.ownsClick()) return
  if (empty.value) return openMenuAt(event.clientX, event.clientY, { place: null, point: null })
  const { place } = picture.whereAt(event.clientX, event.clientY)
  const extend = event.shiftKey || event.ctrlKey || event.metaKey
  const part = extend ? picture.partUnder(event.clientX, event.clientY) : null
  if (part) selection.togglePart(part.node)
  else selection.select(place?.node ?? null, extend)
  stage.value?.focus()
}
const empty = computed(() => session.content.value.nodes.length === 0)

const shapes = useStructureShapesDrop({
  stage, picture, canvas: () => canvas.value, session: () => context.value, menuAt,
  freely: () => session.policy.value.movesFreely,
  dropped: (entry, x, y) => (entry.follow ? menus.follow(x, y, entry.follow)
    : step(entry.commands, entry.names ?? null)),
  focused: () => selection.focus.value,
})
const { drag, plus } = shapes
const clickPlus = (event: MouseEvent, point: CanvasWhere['point']) =>
  openMenuAt(event.clientX, event.clientY, { place: null, point })
/** `Enter` on the "+" `Tab` reached opens its menu there, as a click does (AC-10); false where the focus is no "+". */
const openReached = (): boolean => {
  const point = plus.reached.value
  if (!point) return false
  const at = picture.toClient(point.x, point.y)
  openMenuAt(at.x, at.y, { place: null, point })
  return true
}
const gesture = useStructureGesture({ picture, canvas: () => canvas.value, session: () => context.value,
  apply: session.apply, follow: menus.follow, selected: () => selection.selected.value })
const marks = useStructureMarks({ reading: () => picture.reading.value, canvas: () => canvas.value,
  session: () => context.value, selected: () => selection.selected.value, breaches: () => session.shownBreaches.value,
  meaning: () => gesture.meaning.value, dropping: () => drag.target.value?.where.place?.box ?? null })

/** An entry taken outside a menu (a key, a tag's button, AC-13): applied, or what follows opened by the selection. */
const take = (entry: AddEntry) => {
  if (!entry.follow) {
    return step(entry.commands, entry.names ?? null, entry.tells ?? null, entry.says ?? null, entry.layout)
  }
  const { x, y } = selectionPoint()
  menus.follow(x, y, entry.follow)
}
/** Where a menu for the selection opens: beside it, or at the picture's centre where nothing is selected. */
const selectionPoint = () => picture.besideOf(selection.bounds.value)
const { said, say, at: sayAt } = useSaidLine(selection.bounds, placed)

const keys = useStructureKeys({
  canvas: () => canvas.value, session: () => context.value, selection,
  listening: () => ready.value && !menus.open.value && selection.naming.value === null && !exits.leaving.value
    && !exits.discarding.value,
  focused: () => document.activeElement === stage.value,
  apply: take,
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
  openReached, reachedSays: () => plus.reached.value?.heading ?? null, reading: () => picture.reading.value,
})

/** Leaving never discards silently: with changes the edit bar asks first (owner, D15), as ArchiMate's does. */
const exits = useEditSessionExits({ unsaved: () => session.changes.value.length > 0, save: () => session.save(),
  discard: session.discard, close: () => emit('done') })
const leave = () => exits.done()
/** Opening the diagram a selected part links to (OD-ref), and the new one Save created (SQ-26). */
const links = useStructureLinks({ diagramId: () => props.detail.artifact_id, canvas: () => canvas.value,
  context: () => context.value, session, selection, picture, stage, exits, done: () => emit('done') })
const selectedLink = links.selected
const notices = computed(() => (canvas.value && context.value && picture.reading.value
  ? canvas.value.notices(picture.reading.value, context.value) : []))
const onKey = (event: KeyboardEvent) => {
  if (event.key === 'Escape' && exits.answerEscape()) event.preventDefault()
  else if (event.key === 'Enter' && event.altKey && selectedLink.value) links.open(selectedLink.value)
  else keys.onKey(event)
}

onMounted(async () => {
  window.addEventListener('keydown', onKey)
  ready.value = await session.open()
  void canvas.value?.opens?.(svc, props.detail.artifact_id)
  if (!ready.value) emit('done')
  else await links.restore()
})
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
defineExpose({ leave, done: leave, mayLeave: exits.mayLeave })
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
      :exits="exits"
      :opening="links.opening.value"
      :panel-open="panel.open.value"
      @shapes="panel.toggle"
      @save="links.save"
      @new-tab="links.inNewTab"
      @cancel-open="links.cancel"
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
      <div class="window">
        <div
          ref="stage"
          class="picture"
          :class="{ admits: drag.target.value !== null, drawing: session.drawing.value }"
          :style="{ cursor: gesture.cursor.value ?? undefined }"
          data-testid="structure-canvas-picture"
          tabindex="0"
          aria-label="The diagram; Tab through its parts, right-click or press Menu for what may be added"
          @contextmenu="onContextMenu"
          @click="onClick"
          @dblclick="links.openAt"
          @pointerdown="gesture.press"
          @pointermove="shapes.track($event); gesture.hover($event)"
          @pointerleave="plus.clear"
        >
          <div
            v-if="pictureSvg"
            class="svg-wrap"
            :class="{
              zoomed: zoom.width.value !== null,
              marked: session.findings.value.some((one) => one.severity !== 'error'),
            }"
            :style="zoom.width.value ? { width: zoom.width.value } : undefined"
            v-html="pictureSvg"
          />
          <p
            v-if="ready && empty"
            class="empty"
          >
            This diagram is empty — right-click, or click, to add one.
          </p>
          <CanvasStructureOverlay
            :outlines="selection.outlines.value"
            :marks="marks"
            :said="said"
            :frame="framed"
            :say-at="sayAt"
            :opens="selectedLink ? selection.bounds.value : null"
            :notices="notices"
            @open="selectedLink && links.open(selectedLink)"
            @act="take"
          />
          <CanvasInsertionPluses
            :points="gesture.active.value ? [] : plus.shown.value"
            :target="shapes.target.value?.id ?? null"
            :reached="plus.reached.value?.id ?? null"
            :placed="placed"
            @open="clickPlus"
          />
          <CanvasFindingMarks
            :findings="session.findings.value"
            :places="picture.reading.value?.places ?? []"
            :placed="placed"
            :loose-ends="session.looseEnds.value"
          />
        </div>
        <DiagramViewportControls
          :zoom="zoom"
          :is-transformed="false"
          :is-fullscreen="false"
          :can-fullscreen="false"
          :creates="CREATES"
        />
      </div>
      <CanvasPropertiesPanel
        v-if="ready"
        :sheet="selection.sheet.value"
        :count="selection.selected.value.length"
        :node="selection.focus.value"
        :findings="session.findings.value"
        @apply="session.apply"
        @ask="menus.follow(0, 0, { confirm: $event })"
      />
    </div>
    <p
      v-if="canvas"
      class="hint"
      data-testid="structure-canvas-hint"
    >
      {{ canvas.hint }}
    </p>
    <CanvasNamingPopover
      :selection="selection"
      :picture="picture"
      :steps="session"
      @done="stage?.focus()"
    />
    <CanvasStructurePopups
      :open="menus.open.value"
      :preview="drag.preview.value ?? gesture.preview.value"
      @choose="beyond.taken($event) || menus.choose($event)"
      @option="menus.chooseOption"
      @confirm="menus.confirm"
      @link="menus.link"
      @link-new="menus.linkNew"
      @cover="menus.cover"
      @enter="menus.enter"
      @decide="menus.enter"
      @close="menus.close"
    />
  </div>
</template>

<style src="./canvasPopover.css"></style>

<style scoped>
.structure-editor { display: flex; flex-direction: column; gap: 8px; }
.err { margin: 0; color: var(--danger, #b91c1c); }
.body { display: flex; gap: 10px; align-items: stretch; }
/* The window holds the zoom cluster still while the picture scrolls under it; its hint is the line under the canvas. */
.window { position: relative; flex: 1; min-width: 0; display: flex; --viewport-hint-height: 0px; }
.picture { position: relative; flex: 1; min-width: 0; min-height: 420px; overflow: auto;
  border: 1px solid var(--border); border-radius: 8px; background: var(--surface); }
.picture:focus-visible { outline: 2px solid var(--accent, #2563eb); outline-offset: -2px; }
.picture.admits { outline: 2px dashed var(--ok, #16a34a); outline-offset: -4px; }
.picture.drawing .svg-wrap { opacity: .7; }
/* The picture fits the width beside the panels (no sideways scroll at 1440 px); PlantUML's own inline height would
   stretch it, so the height follows the width. A finding's mark sits right of its part's top-right corner: with any,
   the picture keeps room for one beside its rightmost part. */
.svg-wrap { display: block; padding: 8px; }
.svg-wrap.marked { padding-right: 48px; }
.svg-wrap :deep(svg) { display: block; max-width: 100%; height: auto !important; }
/* Zoomed, the picture is as wide as the zoom makes it, and the paper scrolls. */
.svg-wrap.zoomed :deep(svg) { width: 100% !important; max-width: none; }
.empty { position: absolute; inset: 40% 0 auto; margin: 0; text-align: center; color: var(--text-muted); }
.hint { margin: 0; color: var(--text-muted); font-size: 12px; }
</style>
