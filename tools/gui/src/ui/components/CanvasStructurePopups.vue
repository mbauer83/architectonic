<script setup lang="ts">
/**
 * What a structure canvas shows above the page (canvas stage 4): the menu, chooser or counted deletion open at the
 * pointer — kept on the screen, moved up and left by what would fall off its edges — and, during a drag, the
 * preview that follows the pointer (`CanvasDragPreview`). Names no type.
 */
import { nextTick, ref, watch } from 'vue'
import type { ChooserOption, LinkedDiagram } from '../../domain/canvasMenu'
import CanvasDiagramLinkForm from './CanvasDiagramLinkForm.vue'
import CanvasPartsForm from './CanvasPartsForm.vue'
import type { AddEntry } from '../../domain/partCommands'
import type { OpenAtPointer } from '../composables/useCanvasMenus'
import type { DragPreview } from '../composables/useShapesDrag'
import CanvasMenu from './CanvasMenu.vue'
import { addEntryItems, entryChosen } from './canvasMenu'
import CanvasCountedDeletion from './CanvasCountedDeletion.vue'
import CanvasDragPreview from './CanvasDragPreview.vue'
import CanvasTypeChooser from './CanvasTypeChooser.vue'

const props = defineProps<{ open: OpenAtPointer | null; preview: DragPreview | null }>()
const emit = defineEmits<{
  choose: [entry: AddEntry]; option: [option: ChooserOption]; confirm: []; close: []
  link: [parts: readonly string[], diagram: LinkedDiagram]; linkNew: [parts: readonly string[], name: string]
  cover: [parts: readonly string[]]
}>()

/** An entry of the open menu, chosen by its place in it. */
const chosen = (entries: readonly AddEntry[], id: string) => {
  const entry = entryChosen(entries, id)
  if (entry) emit('choose', entry)
}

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
      <div
        v-if="'menu' in open"
        :key="open.menu.heading"
        class="canvas-pop"
        data-testid="canvas-add-menu"
      >
        <CanvasMenu
          :heading="open.menu.heading"
          :items="addEntryItems(open.menu.entries)"
          @choose="chosen('menu' in open ? open.menu.entries : [], $event)"
          @close="emit('close')"
        />
        <p
          v-if="!open.menu.entries.length"
          class="canvas-pop__none"
        >
          Nothing can be added here.
        </p>
      </div>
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
  </Teleport>
  <CanvasDragPreview :preview="preview" />
</template>

<style scoped>
.menu-at { position: fixed; z-index: 50; }
.canvas-pop__none { margin: 4px 8px 6px; color: var(--text-muted); font-size: 12.5px; }
/* A form opened here sits in the popup, which keeps it on the screen: not fixed on its own. */
.menu-at .canvas-pop { position: static; }
.modal { position: fixed; inset: 0; z-index: 70; display: grid; place-items: center; background: rgba(0, 0, 0, .25); }
</style>
