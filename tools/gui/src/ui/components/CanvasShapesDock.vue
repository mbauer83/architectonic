<script setup lang="ts">
/**
 * The Shapes panel on a canvas the session arranges (ArchiMate; owner 2026-11-27): the element types the diagram
 * type accepts, grouped by the ontology's layers, dragged onto the picture. Over open paper, or a box that takes
 * the type, the drop target admits it and a release opens the new-element form on that type, where it was dropped
 * — the create picker's own path. Anywhere else the drag is refused without a word (owner, drag feedback).
 */
import { computed, inject, onMounted, ref } from 'vue'
import { Effect } from 'effect'
import { modelServiceKey } from '../keys'
import { getDomainLabel } from '../lib/domains'
import { useShapesDrag } from '../composables/useShapesDrag'
import CanvasShapesPanel from './CanvasShapesPanel.vue'
import CanvasKindGlyph from './CanvasKindGlyph.vue'
import type { DropPoint as Point, ShapeGroup, ShapesDropTarget } from './canvasShapes'
import { typeWords } from './canvasTypeList'

const props = defineProps<{ diagramType: string; host: HTMLElement | null; target: ShapesDropTarget | null }>()
const emit = defineEmits<{ close: [] }>()
const svc = inject(modelServiceKey)!
const rows = ref<readonly { type: string; domain: string }[]>([])
const error = ref('')

onMounted(async () => {
  try {
    const listed = await Effect.runPromise(svc.listDiagramElementTypes(props.diagramType))
    rows.value = listed.map((row) => ({ type: String(row.artifact_type), domain: String(row.domain) }))
  } catch (failure) {
    error.value = String(failure)
  }
})

const groups = computed((): readonly ShapeGroup[] => [...new Set(rows.value.map((row) => row.domain))]
  .map((domain) => ({
    key: domain, heading: getDomainLabel(domain),
    kinds: rows.value.filter((row) => row.domain === domain)
      .map((row) => ({ kind: row.type, label: typeWords(row.type) })),
  })))
const domainOf = (type: string): string => rows.value.find((row) => row.type === type)?.domain ?? ''

const dock = ref<HTMLElement | null>(null)
const within = (box: DOMRect | undefined, x: number, y: number): boolean =>
  Boolean(box && x >= box.left && x <= box.right && y >= box.top && y <= box.bottom)
/** On the picture, and not on the panel, which lies over the picture's left edge. */
const inside = (x: number, y: number): boolean =>
  within(props.host?.getBoundingClientRect(), x, y) && !within(dock.value?.getBoundingClientRect(), x, y)
const drag = useShapesDrag<Point>(
  (type, clientX, clientY) => {
    const point = { clientX, clientY }
    return inside(clientX, clientY) && props.target?.admitsAt(point, type, domainOf(type)) ? point : null
  },
  (type, point) => props.target?.createAt(point, type),
)
</script>

<template>
  <div
    ref="dock"
    class="dock"
    @pointerdown.stop
    @mousedown.stop
    @contextmenu.stop
  >
    <CanvasShapesPanel
      :groups="groups"
      @close="emit('close')"
      @press="drag.press"
    />
    <p
      v-if="error"
      class="dock__err"
    >
      {{ error }}
    </p>
    <Teleport to="body">
      <div
        v-if="drag.preview.value"
        class="dock__ghost"
        :class="{ refused: !drag.preview.value.admitted }"
        :style="{ left: `${drag.preview.value.x + 8}px`, top: `${drag.preview.value.y + 8}px` }"
        data-testid="shapes-drag-preview"
      >
        <CanvasKindGlyph
          :type="drag.preview.value.kind"
          :size="14"
        />{{ drag.preview.value.label }}
      </div>
    </Teleport>
  </div>
</template>

<style scoped>
.dock { position: absolute; left: 8px; top: 8px; bottom: 40px; z-index: 5; display: flex; flex-direction: column; }
.dock :deep(.shapes) { flex: 1; box-shadow: 0 4px 14px rgba(0, 0, 0, .08); }
.dock__err { color: var(--danger, #b91c1c); font-size: 12px; }
.dock__ghost { position: fixed; z-index: 60; display: flex; gap: 6px; align-items: center; padding: 4px 8px;
  border: 1px dashed var(--accent, #2563eb); border-radius: 6px; background: var(--surface); pointer-events: none;
  font-size: 12px; }
.dock__ghost.refused { opacity: .4; }
</style>
