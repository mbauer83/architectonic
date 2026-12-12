<script setup lang="ts">
/**
 * A multi-selection's menu (Q14): *Align ▸* — left edges, centres, right edges, top edges, middles,
 * bottom edges — and *Distribute ▸* — horizontally, vertically — then removing the selection from the
 * diagram, or deleting it from the model, which the editor asks about first (*delete*, B201). Align
 * needs two elements and Distribute three, the outer two staying; boxes move with their members, so
 * only elements are counted. Each command is one undoable step.
 */
import { computed, ref } from 'vue'
import type { AlignEdge, DistributeAxis } from '../../domain/layout/layoutIntents'
import {
  ALIGN_EDGE_NAMES, DISTRIBUTE_AXIS_NAMES, LEAST_TO_ALIGN, LEAST_TO_DISTRIBUTE,
} from '../../domain/layout/layoutIntents'
import { capitalised } from '../../domain/words'
import { alignedSelection, distributedSelection, elementsOf } from '../../domain/layout/canvasSelection'
import type { DiagramEditing } from '../composables/useDiagramEditing'
import type { CanvasWords } from './canvasWords'
import CanvasMenu from './CanvasMenu.vue'
import CanvasLabelForm from './CanvasLabelForm.vue'
import { useCanvasBoxes } from '../composables/useCanvasBoxes'
import type { CanvasMenuItem } from './canvasMenu'
import { STACKING_ITEMS, restackOf } from './canvasElementMenu'
import { newDiagramItem, useNewDiagram } from './canvasNewDiagram'

const props = defineProps<{ editing: DiagramEditing; selection: readonly string[]; words: CanvasWords }>()
/** *newDiagram*: a new diagram is to start with the selection (`canvasNewDiagram.ts`). */
const emit = defineEmits<{ done: []; close: []; delete: []; newDiagram: [] }>()
const offersNewDiagram = useNewDiagram() !== null

const EDGES = ALIGN_EDGE_NAMES.map(([edge, name]) => [edge, capitalised(name)] as const)
const AXES = DISTRIBUTE_AXIS_NAMES.map(([axis, name]) => [axis, capitalised(name)] as const)

const page = ref<'top' | 'align' | 'distribute' | 'box'>('top')
const boxes = useCanvasBoxes(props.editing)
const boxed = async (label: string) => {
  if (await boxes.newBox(props.selection, label)) emit('done')
  else emit('close')
}
const elements = computed(() => {
  const where = props.editing.session.placement.value
  return where ? elementsOf(props.selection, where).size : 0
})

const align = (edge: AlignEdge) => {
  props.editing.session.change((geometry, now, where) => alignedSelection(geometry, now, where, props.selection, edge))
  emit('done')
}
const distribute = (axis: DistributeAxis) => {
  props.editing.session.change((geometry, now, where) =>
    distributedSelection(geometry, now, where, props.selection, axis))
  emit('done')
}
const remove = () => {
  props.editing.remove(props.selection)
  emit('done')
}

const heading = computed(() => page.value === 'top' ? `${props.selection.length} selected`
  : `${page.value === 'align' ? 'Align' : 'Distribute'} ${elements.value} elements`)
const items = computed((): readonly CanvasMenuItem[] => {
  if (page.value === 'align') {
    return [...EDGES.map(([edge, name]) => ({ id: edge, label: name, command: 'selection.align' as const })),
      { id: 'back', label: '‹ Back', divider: true }]
  }
  if (page.value === 'distribute') {
    return [...AXES.map(([axis, name]) => ({
      id: axis, label: name, hint: 'equal gaps, the outer two stay', command: 'selection.distribute' as const,
    })),
      { id: 'back', label: '‹ Back', divider: true }]
  }
  return [
    { id: 'align', label: 'Align ▸', hint: 'left · centres · right · top · middles · bottoms',
      command: 'selection.align',
      disabled: elements.value < LEAST_TO_ALIGN },
    ...elements.value >= LEAST_TO_DISTRIBUTE
      ? [{ id: 'distribute', label: 'Distribute ▸', hint: 'horizontally · vertically',
        command: 'selection.distribute' as const }]
      : [],
    ...props.words.newBoxEntry
      ? [{ id: 'box', label: props.words.newBoxEntry, hint: 'a labelled box on this diagram round what is selected',
        command: 'selection.box' as const,
        disabled: elements.value === 0 }]
      : [],
    ...offersNewDiagram ? [{ ...newDiagramItem(elements.value), divider: false }] : [],
    ...STACKING_ITEMS,
    ...props.words.removeEntry
      ? [{ id: 'remove', label: props.words.removeEntry, hint: props.words.removeHint, shortcut: props.words.removeKey,
        command: 'selection.remove' as const,
        divider: true }]
      : [],
    { id: 'delete', label: props.words.deleteEntry, hint: props.words.deleteHint, command: 'selection.delete',
      disabled: elements.value === 0 },
  ]
})
const choose = (id: string) => {
  const how = restackOf(id)
  if (how) {
    props.editing.restack(props.selection, how)
    emit('done')
  } else if (id === 'back') page.value = 'top'
  else if (id === 'align' || id === 'distribute' || id === 'box') page.value = id
  else if (id === 'remove') remove()
  else if (id === 'delete') emit('delete')
  else if (id === 'new-diagram') emit('newDiagram')
  else if (page.value === 'align') align(id as AlignEdge)
  else distribute(id as DistributeAxis)
}
</script>

<template>
  <CanvasLabelForm
    v-if="page === 'box'"
    title="Put in a new box"
    value=""
    field="Label"
    note="The box is drawn on this diagram only; the model has no boxes."
    @keep="boxed"
    @cancel="emit('close')"
  />
  <CanvasMenu
    v-else
    :heading="heading"
    :label="page === 'top' ? 'Selection' : page === 'align' ? 'Align' : 'Distribute'"
    :items="items"
    @choose="choose"
    @close="emit('close')"
  />
</template>
