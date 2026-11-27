<script setup lang="ts">
/**
 * Editing a diagram's own content on its page, for a type that declares its structure (plan §5 stage 3, the
 * seam's proof): the stored picture, a right-click / `Menu` / `Shift`+`F10` / `N` menu offering only what the
 * declaration admits there, the optional Shapes panel whose drops answer as the menu would, one undo history and
 * one Save. Where the picture is read so that a point names a lane, a lifeline or a card is each type's own
 * canvas (stages 4a–4c); until then every place here is the paper.
 *
 * Names no type: the kinds, their words and their order come from the served declaration.
 */
import { computed, inject, onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'
import type { DiagramDetail } from '../../domain/schemas/diagrams'
import type { AddEntry } from '../../domain/partCommands'
import { kindWords } from '../../domain/partCommands'
import { modelServiceKey } from '../keys'
import { useStructureEditing } from '../composables/useStructureEditing'
import { useShapesDrag } from '../composables/useShapesDrag'
import { useShapesPanel } from '../composables/useShapesPanel'
import { isTypingIn } from '../lib/keyboardScheme'
import CanvasAddMenu from './CanvasAddMenu.vue'
import CanvasShapesPanel from './CanvasShapesPanel.vue'
import type { ShapeGroup } from './canvasShapes'
import CanvasKindGlyph from './CanvasKindGlyph.vue'

const props = defineProps<{ detail: DiagramDetail; svgHtml: string | null }>()
const emit = defineEmits<{ done: []; saved: [] }>()
const svc = inject(modelServiceKey)!
const session = useStructureEditing(svc, computed(() => props.detail), () => emit('saved'))
const ready = ref(false)
const picture = ref<HTMLElement | null>(null)
/** The open menu: where it is drawn and what it offers. */
const menu = shallowRef<{ x: number; y: number; entries: readonly AddEntry[] } | null>(null)
const panel = useShapesPanel(() => ready.value)

const groups = computed((): readonly ShapeGroup[] => [{
  key: 'kinds', heading: null,
  kinds: session.shapes.value.map((kind) => ({ kind, label: kindWords(kind) })),
}])

const openMenu = (x: number, y: number) => {
  menu.value = { x, y, entries: session.entriesAt(null) }
}
const onContextMenu = (event: MouseEvent) => {
  event.preventDefault()
  openMenu(event.clientX, event.clientY)
}
const choose = (entry: AddEntry) => {
  session.choose(entry)
  menu.value = null
}

/** Over the picture, a kind the paper admits may be dropped; anywhere else nothing is (owner, drag feedback). */
const overPicture = (x: number, y: number): boolean => {
  const box = picture.value?.getBoundingClientRect()
  return Boolean(box && x >= box.left && x <= box.right && y >= box.top && y <= box.bottom)
}
const drag = useShapesDrag<'paper'>(
  (kind, x, y) => (overPicture(x, y) && session.admits(kind, null) ? 'paper' : null),
  (kind) => {
    const entry = session.entriesAt(null).find((one) => one.kind === kind)
    if (entry) session.choose(entry)
  },
)

/** `Menu`, `Shift`+`F10` and `N` open the menu at the picture's centre; `Ctrl`+`Z` / `Ctrl`+`Y` step the history. */
const onKey = (event: KeyboardEvent) => {
  if (!ready.value || isTypingIn(event.target) || menu.value) return
  const mod = event.ctrlKey || event.metaKey
  const opens = event.key === 'ContextMenu' || (event.shiftKey && event.key === 'F10')
    || (!mod && !event.altKey && (event.key === 'n' || event.key === 'N') && !event.shiftKey)
  if (opens) {
    const box = picture.value?.getBoundingClientRect()
    openMenu(box ? box.left + box.width / 2 : 0, box ? box.top + box.height / 3 : 0)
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
</script>

<template>
  <div
    v-if="ready"
    class="structure-editor"
    data-testid="structure-canvas-editor"
    :data-arrangement="session.policy.value.kind"
  >
    <div
      class="bar"
      role="toolbar"
      aria-label="Edit bar"
    >
      <button
        type="button"
        :disabled="!session.canUndo.value"
        :title="session.undoName.value ? `Undo: ${session.undoName.value}` : 'Undo'"
        @click="session.undo"
      >
        Undo
      </button>
      <button
        type="button"
        :disabled="!session.canRedo.value"
        @click="session.redo"
      >
        Redo
      </button>
      <button
        type="button"
        :aria-pressed="panel.open.value"
        data-testid="shapes-toggle"
        @click="panel.toggle"
      >
        ▤ Shapes
      </button>
      <span class="bar__grow" />
      <span
        class="bar__count"
        data-testid="structure-changes"
        :title="session.changes.value.map((change) => change.text).join('\n')"
      >{{ plural(session.changes.value.length) }}</span>
      <button
        type="button"
        :disabled="!session.canUndo.value"
        @click="session.discard"
      >
        Discard
      </button>
      <button
        type="button"
        class="primary"
        :disabled="!session.canUndo.value || session.saving.value"
        @click="save"
      >
        Save
      </button>
      <button
        type="button"
        @click="leave"
      >
        Done
      </button>
    </div>
    <p
      v-if="session.error.value"
      class="err"
      role="alert"
    >
      {{ session.error.value }}
    </p>
    <div class="body">
      <CanvasShapesPanel
        v-if="panel.open.value"
        :groups="groups"
        @close="panel.close"
        @press="drag.press"
      />
      <div
        ref="picture"
        class="picture"
        :class="{ admits: drag.target.value !== null }"
        data-testid="structure-canvas-picture"
        tabindex="0"
        aria-label="The diagram; right-click or press Menu for what may be added"
        @contextmenu="onContextMenu"
      >
        <div
          v-if="svgHtml"
          class="svg-wrap"
          v-html="svgHtml"
        />
      </div>
    </div>
    <Teleport to="body">
      <div
        v-if="menu"
        class="menu-at"
        :style="{ left: `${menu.x}px`, top: `${menu.y}px` }"
      >
        <CanvasAddMenu
          heading="Here"
          :entries="menu.entries"
          @choose="choose"
          @close="menu = null"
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
    </Teleport>
  </div>
</template>

<style scoped>
.structure-editor { display: flex; flex-direction: column; gap: 8px; }
.bar { display: flex; align-items: center; gap: 6px; padding: 6px 10px; border: 1px solid var(--border);
  border-radius: 8px; background: var(--surface); }
.bar button { padding: 4px 10px; border: 1px solid var(--border); border-radius: 6px; background: none;
  color: inherit; font: inherit; cursor: pointer; }
.bar button:disabled { opacity: .5; cursor: default; }
.bar button[aria-pressed="true"] { background: var(--accent-soft, rgba(37, 99, 235, .1)); }
.bar button.primary { background: var(--accent, #2563eb); border-color: var(--accent, #2563eb); color: #fff; }
.bar__grow { flex: 1; }
.bar__count { color: var(--accent, #2563eb); }
.err { margin: 0; color: var(--danger, #b91c1c); }
.body { display: flex; gap: 10px; align-items: stretch; }
.picture { flex: 1; min-height: 420px; overflow: auto; border: 1px solid var(--border); border-radius: 8px;
  background: var(--surface); }
.picture.admits { outline: 2px dashed var(--ok, #16a34a); outline-offset: -4px; }
.menu-at { position: fixed; z-index: 50; }
.drag-ghost { position: fixed; z-index: 60; display: flex; gap: 6px; align-items: center; padding: 4px 8px;
  border: 1px dashed var(--accent, #2563eb); border-radius: 6px; background: var(--surface); pointer-events: none;
  font-size: 12px; }
.drag-ghost.refused { opacity: .4; }
</style>
