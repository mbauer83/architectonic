/**
 * Opening the diagram a part links to from a structure canvas (owner OD-ref, SQ-ref2, SQ-ref3): explicit — *Open ↗*
 * on the selected part, a double-click, `Alt`+`Enter` — and never discarding silently. With nothing unsaved it opens
 * at once, in this tab; with unsaved changes the edit session's leave question asks (`useEditSessionExits`), in the
 * words of opening: *Open in a new tab* (nothing is lost), *Save and open*, *Discard and open*, *Cancel*.
 *
 * Before it goes it leaves a return point (`diagramReturn`), so Back restores the picture as it was left. Names no
 * type.
 */
import { shallowRef } from 'vue'
import { useRouter } from 'vue-router'
import type { LinkedDiagram } from '../../domain/canvasMenu'
import { leaveReturnPoint, type ReturnPoint } from '../lib/diagramReturn'
import type { EditSessionExits } from './useEditSessionExits'

/** Where a stored diagram is read. */
export const diagramPath = (id: string): string => `/diagrams/${encodeURIComponent(id)}`

export function useStructureLinkOpening(exits: EditSessionExits, here: () => Omit<ReturnPoint, 'to'> | null) {
  const router = useRouter()
  /** The diagram an open is waiting on while the leave question is asked about it. */
  const opening = shallowRef<LinkedDiagram | null>(null)

  const go = (target: LinkedDiagram) => () => {
    opening.value = null
    const to = router.resolve(diagramPath(target.id)).fullPath
    const point = here()
    if (point) leaveReturnPoint({ ...point, to })
    void router.push(to)
  }

  /** Open `target`: at once with nothing unsaved, else once the question is answered by saving or discarding. */
  const open = (target: LinkedDiagram) => {
    opening.value = target
    if (exits.mayLeave(go(target))) go(target)()
  }

  /** *Open in a new tab*: the session stays as it is, and so does this tab. */
  const inNewTab = () => {
    const target = opening.value
    exits.keepEditing()
    opening.value = null
    if (target) window.open(router.resolve(diagramPath(target.id)).href, '_blank', 'noopener')
  }

  /** *Cancel*: nothing opens, and editing goes on. */
  const cancel = () => {
    exits.keepEditing()
    opening.value = null
  }

  return { opening, open, inNewTab, cancel }
}
