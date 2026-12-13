<script setup lang="ts">
/**
 * The canvas's picture: boxes, elements and lines drawn from the real geometry where they are now, in the
 * one paint order of `canvasPaintOrder`, with the rule breaches over them and handles on the selected
 * shape. Press and drag a shape to move it; a box carries what it holds. Drag a handle to resize.
 * Press a line, or where it ends on an element's edge, to select it and shape it (`useLineGesture`).
 */
import { computed, ref, watch } from 'vue'
import type { Extent } from '../../../domain/layout/geometry'
import { heightOf, widthOf } from '../../../domain/layout/geometry'
import { useEditingPreferences } from '../../composables/useEditingPreferences'
import type { ArrangementSession } from '../../composables/useArrangementSession'
import type { BreachMark } from './canvasDrawing'
import { HANDLE_PIXELS, breachMarksOf, pointsAttribute } from './canvasDrawing'
import { paintOrder } from './canvasPaintOrder'
import type { DrawnRelation, DrawnShape, Piece } from './canvasPieces'
import { drawnRelations, drawnShapes, pieceOf } from './canvasPieces'
import CanvasDrawn, { one } from './CanvasDrawn'
import ArrangingWarnings from './ArrangingWarnings.vue'
import { overlappingEnds } from './arrangingWarnings'
import CanvasDraftMarks from './CanvasDraftMarks.vue'
import CanvasOutlines from './CanvasOutlines.vue'
import CanvasBoxMarks from './CanvasBoxMarks.vue'
import CanvasBreachMarks from './CanvasBreachMarks.vue'
import CanvasSelection from './CanvasSelection.vue'
import CanvasLineHandles from './CanvasLineHandles.vue'
import CanvasGuides from './CanvasGuides.vue'
import type { PlacedPart } from '../../composables/useSurroundPlacement'
import { withoutBends } from '../../../domain/layout/canvasSelection'
import { findingsOn } from '../../../domain/layout/canvasBreaches'
import { LINE_BAND } from '../../../domain/layout/canvasRouteEdits'
import { useCanvasFocus } from '../../composables/useCanvasFocus'
import { useCanvasView } from '../../composables/useCanvasView'
import { useShapeGesture } from '../../composables/useShapeGesture'
import { useLineGesture } from '../../composables/useLineGesture'
import { useArrangingPermitted } from '../../composables/usePermissions'

/** *readonly*: a press picks a shape and nothing moves. The default slot draws over the picture. */
const props = defineProps<{
  session: ArrangementSession; showBreaches?: boolean; readonly?: boolean
  /** The title and the legend, where the page placed them (`useSurroundPlacement`); none, none drawn. */
  surround?: readonly PlacedPart[]
  /** The shapes that draw a draft, by alias: each is marked, and announced as one. */
  drafts?: ReadonlySet<string>
  /** The relations the session would create, by key: drawn in the accent until they are saved (03·8). */
  pendingLines?: ReadonlySet<string>
  /** The shapes something beside the canvas points at, by alias: outlined while it does (01·8). */
  outlined?: readonly string[]
  /** A shape's name in the model, where the page knows it; else the label the picture draws. */
  nameOf?: (alias: string) => string
}>()
const emit = defineEmits<{ pick: [alias: string] }>()

const svg = ref<SVGSVGElement | null>(null)
const prefs = useEditingPreferences()
const { placing, routing } = useArrangingPermitted(() => props.readonly)
const gesture = useShapeGesture(props.session, svg, {
  snapping: () => prefs.snapping.value.value, rectangle: () => prefs.rectangle.value.value,
})
const pick = (event: PointerEvent, alias: string) => { gesture.select(event, alias); emit('pick', alias) }
const focus = useCanvasFocus(props.session, gesture, (alias) => props.drafts?.has(alias) ?? false)

const geometry = computed(() => props.session.geometry.value)
const placement = computed(() => props.session.placement.value)
/** Where the bends the selection holds are, which the selection marks. */
const selectedBends = computed(() => gesture.bends.value.flatMap(({ key, index }) => {
  const at = props.session.arrangement.value?.routes.get(key)?.via?.[index]
  return at ? [{ x: at[0], y: at[1] }] : []
}))
const { viewBox, pixel, aspect, backdropTransform } = useCanvasView(
  props.session, svg, gesture.dragging, () => (props.surround ?? []).map((part) => part.extent))

/** A handle is the same size on screen however far the picture is zoomed out to fit. */
const handleSide = computed((): number => HANDLE_PIXELS * pixel.value)

/** A line selected is the selection: picking one lets go of the shapes, and picking a shape the line. */
const lineGesture = useLineGesture(props.session, svg, pixel, () => gesture.clear())
watch(() => gesture.selection.value, (now) => { if (now.length > 0) lineGesture.clear() })
// A restacking is explicit: the shape last dropped is no longer lifted over what it was stacked behind.
watch(() => props.session.arrangement.value?.z, () => { gesture.lifted.value = null })
const pressShape = (event: PointerEvent, alias: string) => {
  focus.pointed(alias)
  if (!lineGesture.pressNearAnEnd(event)) gesture.press(event, alias)
}
const sweep = (event: PointerEvent) => {
  if (event.button === 0) { lineGesture.clear(); focus.pointed(null) }
  gesture.sweepFrom(event)
}
const selectedLine = computed(() => {
  const routed = lineGesture.routed.value
  return lineGesture.line.value === null || !routed ? null : { line: lineGesture.line.value, course: routed.course }
})

defineExpose({
  /** Whether anything is selected or focused; and clearing both, as Escape's first step does. */
  hasSelection: computed(() =>
    gesture.selection.value.length > 0 || gesture.bends.value.length > 0 || lineGesture.line.value !== null
    || focus.focused.value !== null),
  /** The one shape selected, or null when none or several are; and every shape selected. */
  selected: gesture.selected,
  selection: gesture.selection,
  /** The bends a selection rectangle picked up (sketch 02·8); and removing them, as Delete does. */
  selectedBends: gesture.bends,
  removeSelectedBends: (): boolean => {
    const picked = gesture.bends.value
    if (picked.length === 0) return false
    props.session.change((_drawn, now) => withoutBends(now, picked))
    gesture.bends.value = []
    return true
  },
  /** The line selected, by its place on the picture; null when none is. */
  selectedLine: lineGesture.line,
  clearSelection: () => { gesture.clear(); lineGesture.clear(); focus.clear() },
  /** Select the one shape *alias*, as a press on it would: what was just added, so the arrows move it. */
  select: (alias: string) => { lineGesture.clear(); gesture.selection.value = [alias]; focus.pointed(alias) },
  /** The element focus the keys move (`useCanvasFocus`): where it is, as announced; and the arrows on a label. */
  focus: { step: focus.step, enter: focus.enter, towards: focus.towards, selectAll: focus.selectAll },
  focusedExtent: focus.extent,
  announced: computed(() => [focus.announced.value, ...findingsAbout(focus.focused.value)].filter(Boolean).join('. ')),
  nudgeLabel: lineGesture.nudgeLabel,
  /** Delete on a picked bend removes it, as one step; answers whether there was one. */
  removePickedBend: () => lineGesture.removePickedBend(),
  /** Begin a selection rectangle from a press beside the picture, on the page's empty paper: not a control. */
  sweepFrom: (event: PointerEvent) => {
    if (!(event.target instanceof Element && event.target.closest('button, a, input, select, textarea'))) {
      sweep(event)
    }
  },
})

/** Every shape and line where it is now, drawn as PlantUML or the composer drew it (`canvasPieces`). */
const shapes = computed((): ReadonlyMap<string, DrawnShape> => {
  const drawn = geometry.value
  const where = placement.value
  return drawn && where ? drawnShapes(drawn, where, props.session.reshaped.value) : new Map()
})
const lines = computed((): ReadonlyMap<number, DrawnRelation> => {
  const drawn = geometry.value
  const anchors = new Map([...props.session.arrangement.value?.routes ?? []]
    .flatMap(([key, route]) => (route.label ? [[key, route.label] as const] : [])))
  return drawn ? drawnRelations(drawn, props.session.courses.value, props.session.routes.value === null, anchors)
    : new Map()
})

/** The picture back to front (`canvasPaintOrder`): shapes by nesting, then lines, then labels. */
const pieces = computed((): Piece[] => {
  const drawn = geometry.value
  const where = placement.value
  return drawn && where ? paintOrder(drawn, where, gesture.lifted.value, props.session.arrangement.value?.z)
    .flatMap((painted) => pieceOf(painted, shapes.value, lines.value)) : []
})

/**
 * The shape being dragged to move it, drawn see-through until it is dropped so the user sees what it
 * covers; null when nothing is. Only the shape pressed — what it holds is drawn as ever — and not one
 * being resized, which is painted under the siblings it grows over and so covers nothing.
 */
const carried = computed((): string | null => {
  const lift = gesture.lifted.value
  return gesture.dragging.value && lift?.how === 'moved' ? lift.alias : null
})

const ends = (relationIndex: number): Extent[] => {
  const relation = geometry.value?.relations.find((one) => one.index === relationIndex)
  const where = placement.value
  if (!relation || !where) return []
  return [relation.source, relation.target].flatMap((alias) => {
    const extent = where.elements.get(alias) ?? where.boxes.get(alias)
    return extent ? [extent] : []
  })
}

const marks = computed((): BreachMark[] =>
  (props.showBreaches ? breachMarksOf(props.session.breaches.value, ends) : []))

/** While the layout is checked, what each outlined shape breaks, by alias: said beside it once it is selected or
 * the keyboard is on it, and announced with its name. */
const findingsAbout = (alias: string | null): readonly string[] =>
  (props.showBreaches && alias !== null ? findingsOn(props.session.breaches.value, alias, geometry.value) : [])
/** The shapes the warnings tag as connected elements over each other (`ArrangingWarnings`), each with the
 * bottom of the pair its tag is set below. */
const overlapped = computed((): ReadonlyMap<string, number> => {
  const where = placement.value
  const relations = new Map((geometry.value?.relations ?? []).map((one) => [one.index, one]))
  const below = new Map<string, number>()
  for (const index of overlappingEnds(props.session.breaches.value)) {
    const relation = relations.get(index)
    const ends = relation ? [relation.source, relation.target] : []
    const bottom = Math.max(...ends.map((alias) => where?.elements.get(alias)?.bottom ?? Number.NEGATIVE_INFINITY))
    for (const alias of ends) below.set(alias, Math.max(below.get(alias) ?? bottom, bottom))
  }
  return below
})
const findingsShown = computed(() => {
  const where = placement.value
  const shown = new Set([...gesture.selection.value, ...(focus.focused.value === null ? [] : [focus.focused.value])])
  return [...shown].flatMap((alias) => {
    const extent = where?.elements.get(alias) ?? where?.boxes.get(alias)
    const findings = findingsAbout(alias)
    return extent && findings.length > 0 ? [{ alias, extent, findings, below: overlapped.value.get(alias) }] : []
  })
})

/** The shapes selected, whose own outline shows it; and the lines still to be created, by their place. */
const chosen = computed(() => new Set(gesture.selection.value))
const pending = computed(() => new Set((geometry.value?.relations ?? [])
  .filter((one) => one.key !== undefined && props.pendingLines?.has(one.key)).map((one) => one.index)))

/** The shapes back to front, as painted: what the marks read what covers what from. */
const shapeOrder = computed(() => pieces.value.flatMap((piece) => (piece.kind === 'shape' ? [piece.shape.alias] : [])))

</script>

<template>
  <svg
    ref="svg"
    class="lab-canvas"
    :viewBox="viewBox"
    :style="{ aspectRatio: aspect }"
    data-testid="layout-lab-canvas"
    @pointerdown="readonly ? gesture.clear() : sweep($event)"
  >
    <!-- The picture itself, without the marks and handles drawn over it: what the overview shows. -->
    <g data-picture-drawing>
      <CanvasDrawn
        v-if="geometry"
        class="lab-backdrop"
        :nodes="geometry.backdrop"
        :transform="backdropTransform"
      />
      <CanvasDrawn
        v-for="(around, index) in surround ?? []"
        :key="`surround-${index}`"
        class="lab-surround"
        data-testid="canvas-surround"
        :nodes="one(around.part.drawing)"
        :transform="`translate(${around.by.x} ${around.by.y})`"
      />

      <template
        v-for="piece in pieces"
        :key="piece.key"
      >
        <g
          v-if="piece.kind === 'shape'"
          :class="[piece.shape.isBox ? 'lab-box' : 'lab-element', {
            'lab-carried': piece.shape.alias === carried, 'lab-selected': chosen.has(piece.shape.alias),
          }]"
          :data-alias="piece.shape.alias"
          :data-selected="chosen.has(piece.shape.alias) ? '' : undefined"
          data-painted="shape"
          @pointerdown="placing ? pressShape($event, piece.shape.alias) : pick($event, piece.shape.alias)"
        >
          <CanvasDrawn
            :nodes="one(piece.shape.drawing.drawing)"
            :transform="piece.shape.drawing.transform"
          />
          <rect
            v-if="piece.shape.body"
            class="lab-body"
            :x="piece.shape.body.left"
            :y="piece.shape.body.top"
            :width="widthOf(piece.shape.body)"
            :height="heightOf(piece.shape.body)"
            @pointerdown="readonly ? pick($event, piece.shape.alias) : gesture.sweepFrom($event, piece.shape.alias)"
          />
          <rect
            class="lab-grip"
            :x="piece.shape.region.left"
            :y="piece.shape.region.top"
            :width="widthOf(piece.shape.region)"
            :height="heightOf(piece.shape.region)"
          />
        </g>
        <!-- A press anywhere on the line selects it: its band, or its drawn stroke, which is painted over
             the band and is what a click aimed at the line lands on. -->
        <g
          v-else-if="piece.kind === 'line'"
          :class="['lab-line', { 'lab-line--pending': pending.has(piece.relation) }]"
          :data-relation="piece.relation"
          data-painted="line"
          @pointerdown="readonly || lineGesture.pressLine($event, piece.relation)"
        >
          <polyline
            v-if="!readonly"
            class="lab-line-hit"
            :points="pointsAttribute(session.courses.value.get(piece.relation) ?? [])"
            :stroke-width="`${LINE_BAND}px`"
          />
          <CanvasDrawn
            v-if="piece.drawn.asDrawn"
            :nodes="one(piece.drawn.asDrawn)"
          />
          <template v-else>
            <CanvasDrawn :nodes="one(piece.drawn.along.line)" />
            <CanvasDrawn
              v-for="(end, side) in piece.drawn.along.ends"
              :key="side"
              :nodes="end.marks"
              :transform="end.transform"
            />
          </template>
        </g>
        <g
          v-else
          :class="['lab-line-label', { 'lab-line-label--movable': routing }]"
          :data-relation="piece.relation"
          data-painted="label"
          @pointerdown="readonly || (routing ? lineGesture.pressLabel : lineGesture.pressLine)($event, piece.relation)"
        >
          <CanvasDrawn
            :nodes="piece.label.texts"
            :transform="piece.label.transform"
          />
        </g>
      </template>
    </g>

    <CanvasBreachMarks
      v-if="showBreaches"
      :marks="marks"
      :geometry="geometry"
      :findings="findingsShown"
      :pixel="pixel"
    />

    <ArrangingWarnings
      :session="session"
      :order="shapeOrder"
      :pixel="pixel"
      :moving="gesture.dragging.value"
      :name-of="nameOf"
    />

    <CanvasDraftMarks
      v-if="drafts?.size"
      :session="session"
      :drafts="drafts"
    />

    <CanvasOutlines
      v-if="outlined?.length"
      :session="session"
      :aliases="outlined"
    />

    <CanvasBoxMarks
      v-if="!readonly"
      :session="session"
    />

    <slot />

    <CanvasGuides :guides="[...gesture.guides.value, ...lineGesture.guides.value]" />

    <CanvasSelection
      :placement="placement"
      :selection="gesture.selection.value"
      :rectangle="gesture.rectangle.value"
      :rule="prefs.rectangle.value.value"
      :ring="focus.ring.value"
      :bends="selectedBends"
      :pixel="pixel"
      :handle-side="handleSide"
      :readonly="!placing"
      @handle="(event, handle) => gesture.press(event, gesture.selected.value ?? '', handle)"
    />

    <CanvasLineHandles
      v-if="routing && selectedLine"
      :line="selectedLine.line"
      :course="selectedLine.course"
      :gesture="lineGesture"
      :label="lines.get(selectedLine.line)?.asDrawn === null ? lines.get(selectedLine.line)?.along.label : null"
      :handle-side="handleSide"
    />
  </svg>
</template>

<style scoped>
/* How the picture looks is PlantUML's drawing; only the canvas's own marks — grips, breaches, handles —
   are styled here. */
.lab-canvas { display: block; width: 100%; height: auto; max-height: 85vh; }
/* The picture is the canvas: no frame of its own, which is the page's to draw for its mode. What is said
   beside a shape at its edge — a warning's tag, a finding — runs on past the picture rather than being cut. */
.lab-canvas { touch-action: none; user-select: none; overflow: visible; }
.lab-backdrop, .lab-surround, .lab-line, .lab-line-label, .lab-box :deep(g), .lab-element :deep(g) {
  pointer-events: none;
}
/* A line is pressed along a band wider than its stroke; a label is moved by its text. */
.lab-line-hit { fill: none; stroke: transparent; pointer-events: stroke; cursor: pointer; }
.lab-line-hit { vector-effect: non-scaling-stroke; }
.lab-line-label--movable { pointer-events: bounding-box; cursor: move; }
.lab-grip { fill: transparent; stroke: none; pointer-events: all; cursor: move; }
/* A box moves by its title band, which shows its whole width under the pointer; its body selects. */
.lab-box > .lab-grip:hover { fill: var(--paper-accent-hover); }
.lab-body { fill: transparent; stroke: none; pointer-events: all; cursor: default; }
/* While a shape is dragged, it is drawn see-through, so what it is passing over — and the lines into
   what it covers — stay in sight until it is dropped. */
.lab-carried { opacity: 0.55; }
/* One selection look in both modes (01·3): an element's own outline turns blue, as the viewer's does. */
.lab-element.lab-selected > g > :deep(g > :first-child) {
  stroke: var(--paper-accent) !important; stroke-width: 2px !important; vector-effect: non-scaling-stroke;
}
/* A relation the session would create is drawn in the accent until Save (03·8). */
.lab-line--pending :deep(:is(path, polyline, polygon, line):not(.lab-line-hit)) {
  stroke: var(--paper-accent) !important;
}
</style>
