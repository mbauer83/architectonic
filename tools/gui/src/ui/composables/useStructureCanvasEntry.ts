/**
 * Whether a diagram's own content is edited on its page, and whether that editing is open (owner OD-edit,
 * SQ-0/DT-0/AC-0): *Edit* and `E` open it in place, *Done* and `Esc` leave it. It is offered where the catalogue says
 * the type edits its own content on the canvas (`edits_content_on_canvas`), a canvas for the type is registered
 * (`structureCanvasFor`), the diagram is this engagement's, and its body is not kept as written by hand (CC-L4).
 * Anywhere else *Edit* keeps opening the type's editor page. Names no type.
 */
import { computed, ref, watch, type Ref } from 'vue'
import { structureCanvasFor } from '../lib/structureCanvases'
import { returnPointFor } from '../lib/diagramReturn'

interface Edited {
  readonly artifact_id: string
  readonly diagram_type: string
  readonly is_global: boolean
  readonly extra?: Readonly<Record<string, unknown>>
}

export function useStructureCanvasEntry(
  editsContent: (diagramType: string) => boolean, detail: Readonly<Ref<Edited | null>>,
) {
  const opened = ref(false)
  /** The type is edited on its canvas, here, whatever its body: what remains is whether the body is the canvas's. */
  const canvasType = computed(() => {
    const one = detail.value
    return one !== null && !one.is_global && editsContent(one.diagram_type)
      && structureCanvasFor(one.diagram_type) !== null
  })
  const byHand = computed(() => detail.value?.extra?.['manual-layout'] === true)
  const offered = computed(() => canvasType.value && !byHand.value)
  const enter = () => { if (offered.value) opened.value = true }
  // Back from a diagram a link opened (SQ-ref4): edit mode again only where it was left in edit mode with nothing
  // unsaved; the editor restores the selection and the scroll.
  watch(() => detail.value?.artifact_id, (id) => {
    const point = id ? returnPointFor(id, window.history.state?.forward) : null
    if (point?.editing && !point.unsaved) enter()
  }, { immediate: true })
  const leave = () => { opened.value = false }
  return {
    offered,
    /** A body written by hand is not offered the canvas, which would replace it (CC-L4): the page says so. */
    withheld: computed(() => canvasType.value && byHand.value),
    active: computed(() => opened.value && offered.value), enter, leave,
  }
}
