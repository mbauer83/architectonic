/**
 * Whether a diagram's own content is edited on its page, and whether that editing is open (owner OD-edit,
 * SQ-0/DT-0/AC-0): *Edit* and `E` open it in place, *Done* and `Esc` leave it. It is offered where the catalogue says
 * the type edits its own content on the canvas (`edits_content_on_canvas`), a canvas for the type is registered
 * (`structureCanvasFor`), the diagram is this engagement's, and its body is not kept as written by hand (CC-L4).
 * Anywhere else *Edit* keeps opening the type's editor page. Names no type.
 */
import { computed, ref, type Ref } from 'vue'
import { structureCanvasFor } from '../lib/structureCanvases'

interface Edited {
  readonly diagram_type: string
  readonly is_global: boolean
  readonly extra?: Readonly<Record<string, unknown>>
}

export function useStructureCanvasEntry(
  editsContent: (diagramType: string) => boolean, detail: Readonly<Ref<Edited | null>>,
) {
  const opened = ref(false)
  const offered = computed(() => {
    const one = detail.value
    return one !== null && !one.is_global && one.extra?.['manual-layout'] !== true
      && editsContent(one.diagram_type) && structureCanvasFor(one.diagram_type) !== null
  })
  const enter = () => { if (offered.value) opened.value = true }
  const leave = () => { opened.value = false }
  return { offered, active: computed(() => opened.value && offered.value), enter, leave }
}
