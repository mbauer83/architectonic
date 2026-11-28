<script setup lang="ts">
/**
 * What a structure canvas shows above the page (canvas stage 4): the menu, chooser or counted deletion open at the
 * pointer — kept on the screen, moved up and left by what would fall off its edges — and, during a drag, the
 * preview that follows the pointer with the short text saying why it cannot drop there (OD-refused-drop) or where it
 * goes (the drag's tag). Names no type.
 */
import { nextTick, ref, watch } from 'vue'
import type { ChooserOption, LinkedDiagram } from '../../domain/canvasMenu'
import CanvasDiagramLinkForm from './CanvasDiagramLinkForm.vue'
import CanvasPartsForm from './CanvasPartsForm.vue'
import type { AddEntry } from '../../domain/partCommands'
import type { OpenAtPointer } from '../composables/useCanvasMenus'
import type { DragPreview } from '../composables/useShapesDrag'
import CanvasAddMenu from './CanvasAddMenu.vue'
import CanvasCountedDeletion from './CanvasCountedDeletion.vue'
import CanvasKindGlyph from './CanvasKindGlyph.vue'
import CanvasTypeChooser from './CanvasTypeChooser.vue'

const props = defineProps<{ open: OpenAtPointer | null; preview: DragPreview | null }>()
const emit = defineEmits<{
  choose: [entry: AddEntry]; option: [option: ChooserOption]; confirm: []; close: []
  link: [parts: readonly string[], diagram: LinkedDiagram]; linkNew: [parts: readonly string[], name: string]
  cover: [parts: readonly string[]]
}>()

const popup = ref<HTMLElement | null>(null)
const shift = ref({ x: 0, y: 0 })
watch(() => props.open, async () => {
  shift.value = { x: 0, y: 0 }
  await nextTick()
  const box = popup.value?.getBoundingClientRect()
  if (box) {
    shift.value = {
      x: Math.min(0, window.innerWidth - 8 - box.right), y: Math.min(0, window.innerHeight - 8 - box.bottom),
    }
  }
})
</script>

<template>
  <Teleport to="body">
    <div
      v-if="open && !('confirm' in open)"
      ref="popup"
      class="menu-at"
      :style="{ left: `${Math.max(8, open.x + shift.x)}px`, top: `${Math.max(8, open.y + shift.y)}px` }"
    >
      <CanvasAddMenu
        v-if="'menu' in open"
        :key="open.menu.heading"
        :heading="open.menu.heading"
        :entries="open.menu.entries"
        @choose="emit('choose', $event)"
        @close="emit('close')"
      />
      <CanvasTypeChooser
        v-else-if="'chooser' in open"
        :chooser="open.chooser"
        @choose="emit('option', $event)"
        @close="emit('close')"
      />
      <div
        v-else-if="'link' in open"
        class="canvas-pop canvas-pop--form"
      >
        <CanvasDiagramLinkForm
          :form="open.link"
          @keep="(parts, diagram) => emit('link', parts, diagram)"
          @create="(parts, name) => emit('linkNew', parts, name)"
          @close="emit('close')"
        />
      </div>
      <div
        v-else-if="'cover' in open"
        class="canvas-pop canvas-pop--form"
      >
        <CanvasPartsForm
          :choice="open.cover"
          @keep="emit('cover', $event)"
          @close="emit('close')"
        />
      </div>
    </div>
    <div
      v-if="open && 'confirm' in open"
      class="modal"
    >
      <CanvasCountedDeletion
        :confirmation="open.confirm"
        @confirm="emit('confirm')"
        @cancel="emit('close')"
      />
    </div>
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
.menu-at { position: fixed; z-index: 50; }
/* A form opened here sits in the popup, which keeps it on the screen: not fixed on its own. */
.menu-at .canvas-pop { position: static; }
.modal { position: fixed; inset: 0; z-index: 70; display: grid; place-items: center; background: rgba(0, 0, 0, .25); }
.drag-ghost { position: fixed; z-index: 60; display: flex; gap: 6px; align-items: center; padding: 4px 8px;
  border: 1px dashed var(--accent, #2563eb); border-radius: 6px; background: var(--surface); pointer-events: none;
  font-size: 12px; }
.drag-ghost.refused { opacity: .4; }
.drag-reason { position: fixed; z-index: 60; padding: 2px 6px; border-radius: 4px; background: var(--text, #111);
  color: var(--surface, #fff); font-size: 11.5px; pointer-events: none; }
.drag-reason.says { background: var(--accent, #2563eb); color: #fff; }
</style>
