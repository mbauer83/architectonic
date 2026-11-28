<script setup lang="ts">
/**
 * Naming a part where it is drawn, on a structure canvas (SQ-2, CC-K7 `F2`): the canvas's label form
 * (`CanvasLabelForm`) in a popover over the part, its list of kinds under the name where the type has one. What is
 * typed and chosen joins the step that created the part — one change, one undo — or is a step of its own after
 * `F2`. It is kept on the screen as every canvas popup is (`useViewportFit`): a decision's strip near the window's edge
 * would otherwise run off it (AC-11). Names no type: the naming is the registered canvas's.
 */
import { computed, ref, watch } from 'vue'
import type { PartCommand } from '../../ports/diagramWriteBodies'
import type { StructureSelection } from '../composables/useStructureSelection'
import type { useStructurePicture } from '../composables/useStructurePicture'
import { type ScreenPoint, useViewportFit } from '../composables/useViewportFit'
import CanvasLabelForm from './CanvasLabelForm.vue'

const props = defineProps<{
  selection: StructureSelection
  picture: ReturnType<typeof useStructurePicture>
  /** What the typing proposes: joined to the last step, or a step of its own. */
  steps: { readonly amend: (commands: readonly PartCommand[]) => void
    readonly apply: (commands: readonly PartCommand[]) => void }
}>()
const emit = defineEmits<{ done: [] }>()

const naming = computed(() => props.selection.nameNow.value)
/** Over the part it names, on the screen: a popover of the page, as the canvas's others are. */
const asked = computed((): ScreenPoint | null => {
  const node = naming.value?.node
  const place = node ? props.selection.placeOf(node) : null
  if (!place) return null
  const corner = props.picture.toClient(place.box.x, place.box.y)
  return { x: Math.max(8, corner.x - 6), y: Math.max(8, corner.y - 6) }
})
const pop = ref<HTMLElement | null>(null)
/** Where it is drawn: where it was asked for, moved inside the window as it opens and as it grows. */
const at = ref<ScreenPoint>({ x: 0, y: 0 })
useViewportFit(pop, at, () => naming.value?.node)
watch(asked, (now) => { if (now) at.value = now }, { immediate: true })

/** What is typed joins the step that created the part, or is a step itself; `Tab` out of it names the next part
 * the naming says, joining the same way (the second of two new lanes, AC-2). */
const kept = (typed: string, chosen: string | null, also: Readonly<Record<string, string>> = {}, onward = false) => {
  const now = naming.value
  const joins = props.selection.naming.value?.joins ?? false
  props.selection.stopNaming()
  const commands = now ? now.edit(typed, chosen, also) : []
  if (joins) props.steps.amend(commands)
  else props.steps.apply(commands)
  if (onward && now?.next) props.selection.name(now.next, joins || commands.length > 0)
  else emit('done')
}
const cancelled = () => {
  props.selection.stopNaming()
  emit('done')
}
</script>

<template>
  <Teleport to="body">
    <div
      v-if="naming && asked"
      ref="pop"
      :key="naming.node"
      class="canvas-pop canvas-pop--form"
      :style="{ left: `${at.x}px`, top: `${at.y}px` }"
      data-testid="canvas-in-place-name"
      @keydown.esc.stop="cancelled"
    >
      <CanvasLabelForm
        :title="`Name ${selection.sheet.value?.kind ?? ''}`.trim()"
        :value="naming.value"
        :field="naming.label ?? 'Name'"
        :also="naming.also"
        :optional="(naming.also?.length ?? 0) > 0"
        :onward="naming.next !== undefined"
        :choices="naming.choice?.values"
        :chosen="naming.choice?.current"
        choice-field="Kind"
        :warn="naming.warn"
        @keep="kept"
        @cancel="cancelled"
      />
    </div>
  </Teleport>
</template>
