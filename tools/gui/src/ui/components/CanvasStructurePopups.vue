<script setup lang="ts">
/**
 * What a structure canvas shows above the page (canvas stage 4): the menu, chooser or form open at the pointer, kept
 * on the screen (`useViewportFit`); the counted deletion (CC-B10), the choice (CC-B11) that asks before a step, or
 * the refusal (CC-B12) that names what blocks it; and, during a drag, the preview that follows the pointer
 * (`CanvasDragPreview`). Names no type.
 */
import { ref, watch } from 'vue'
import type { ChooserOption, LinkedDiagram } from '../../domain/canvasMenu'
import CanvasDiagramLinkForm from './CanvasDiagramLinkForm.vue'
import CanvasPartsForm from './CanvasPartsForm.vue'
import CanvasLineEntry from './CanvasLineEntry.vue'
import type { PartCommand } from '../../ports/diagramWriteBodies'
import type { AddEntry } from '../../domain/partCommands'
import type { OpenAtPointer } from '../composables/useCanvasMenus'
import { useViewportFit } from '../composables/useViewportFit'
import type { DragPreview } from '../composables/useShapesDrag'
import CanvasMenu from './CanvasMenu.vue'
import { addEntryItems, entryChosen } from './canvasMenu'
import CanvasCountedDeletion from './CanvasCountedDeletion.vue'
import CanvasChoicePrompt from './CanvasChoicePrompt.vue'
import CanvasBlockedStep from './CanvasBlockedStep.vue'
import CanvasDragPreview from './CanvasDragPreview.vue'
import CanvasTypeChooser from './CanvasTypeChooser.vue'

const props = defineProps<{ open: OpenAtPointer | null; preview: DragPreview | null }>()
const emit = defineEmits<{
  choose: [entry: AddEntry]; option: [option: ChooserOption]; confirm: []; close: []
  link: [parts: readonly string[], diagram: LinkedDiagram]; linkNew: [parts: readonly string[], name: string]
  cover: [parts: readonly string[]]; enter: [commands: readonly PartCommand[]]
  decide: [commands: readonly PartCommand[]]
}>()

/** An entry of the open menu, chosen by its place in it. */
const chosen = (entries: readonly AddEntry[], id: string) => {
  const entry = entryChosen(entries, id)
  if (entry) emit('choose', entry)
}

const popup = ref<HTMLElement | null>(null)
/** Where the open popup is drawn: at the pointer, fitted inside the window as it opens and as it grows. */
const at = ref({ x: 0, y: 0 })
watch(() => props.open, (open) => {
  if (open) at.value = { x: open.x, y: open.y }
}, { immediate: true })
useViewportFit(popup, at, () => props.open)
</script>

<template>
  <Teleport to="body">
    <div
      v-if="open && !('confirm' in open) && !('choice' in open) && !('blocked' in open)"
      ref="popup"
      class="menu-at"
      :style="{ left: `${at.x}px`, top: `${at.y}px` }"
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
      <div
        v-else-if="'entry' in open"
        class="canvas-pop canvas-pop--form"
      >
        <CanvasLineEntry
          :entry="open.entry"
          @keep="emit('enter', $event)"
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
      v-if="open && 'choice' in open"
      class="modal"
    >
      <CanvasChoicePrompt
        :prompt="open.choice"
        @decide="emit('decide', $event)"
        @cancel="emit('close')"
      />
    </div>
    <div
      v-if="open && 'blocked' in open"
      class="modal"
    >
      <CanvasBlockedStep
        :blocked="open.blocked"
        @close="emit('close')"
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
