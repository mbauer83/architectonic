/**
 * What a menu on the diagram canvas reaches beyond the canvas for: an element's own page, and a new diagram
 * started from what is selected (`canvasNewDiagram.ts`). Neither is a step of the edit session.
 */
import type { Ref } from 'vue'
import { useRouter } from 'vue-router'
import { entityDetailRoute } from '../router/artifactRoutes'
import { useNewDiagram } from '../components/canvasNewDiagram'

interface Shape { readonly alias: string; readonly id: string }

export function useCanvasBeyond(members: Ref<readonly Shape[]>, close: () => void) {
  const router = useRouter()
  const newDiagram = useNewDiagram()
  /** An element's menu entry taken, where it is one of these; false for any other. */
  const element = (choice: string, id: string): boolean => {
    if (choice === 'open') window.open(router.resolve(entityDetailRoute(id)).href, '_blank', 'noopener')
    else if (choice === 'new-diagram') newDiagram?.([id])
    else return false
    close()
    return true
  }
  /** A new diagram of the selected shapes' elements; a box has none, and an element drawn twice counts once. */
  const selection = (aliases: readonly string[]) => {
    const ids = members.value.filter((shape) => aliases.includes(shape.alias)).map((shape) => shape.id)
    newDiagram?.([...new Set(ids)])
    close()
  }
  return { offersNewDiagram: newDiagram !== null, element, selection }
}
