/**
 * Dropping a Shapes-panel kind on a structure canvas (CC-B5, CC-B6, OD-drag, OD-refused-drop): during the drag the
 * insertion points whose menu offers the kind are the only drop targets (with none drawn yet, the paper is), the
 * hover "+" shows the nearest point otherwise, and where nothing takes the kind the type's short text says why.
 * The drop is the entry the menu there would offer, applied as that entry would be. Names no type.
 */
import { computed, type Ref } from 'vue'
import type { AddEntry } from '../../domain/partCommands'
import type { CanvasMenu, CanvasSession, CanvasWhere, StructureCanvas } from '../lib/structureCanvases'
import { useInsertionPlus } from './useInsertionPlus'
import { useShapesDrag } from './useShapesDrag'
import type { useStructurePicture } from './useStructurePicture'

interface Sources {
  readonly stage: Readonly<Ref<HTMLElement | null>>
  readonly picture: ReturnType<typeof useStructurePicture>
  readonly canvas: () => StructureCanvas | null
  readonly session: () => CanvasSession | null
  readonly menuAt: (where: CanvasWhere) => CanvasMenu | null
  /** Whether the arrangement is free: a kind may then also drop on the place under the pointer (a card, the paper),
   * where no insertion point takes it — positions are the layout's, not an order's. */
  readonly freely: () => boolean
  /** The entry the menu at the drop offers for the kind, dropped at a screen point. */
  readonly dropped: (entry: AddEntry, x: number, y: number) => void
  /** The id the keyboard focus is on: where it is an insertion point, its "+" shows (AC-10). */
  readonly focused?: () => string | null
}

export function useStructureShapesDrop(
  { stage, picture, canvas, session, menuAt, freely, dropped, focused }: Sources,
) {
  const overPicture = (x: number, y: number): boolean => {
    const box = stage.value?.getBoundingClientRect()
    return Boolean(box && x >= box.left && x <= box.right && y >= box.top && y <= box.bottom)
  }

  const drag = useShapesDrag<{ where: CanvasWhere; entry: AddEntry }>(
    (kind, x, y) => {
      const offering = (where: CanvasWhere | null) => {
        const entry = where ? menuAt(where)?.entries.find((one) => one.kind === kind) : undefined
        return where && entry ? { where, entry } : null
      }
      return offering(dropWhere(x, y))
        ?? (freely() && overPicture(x, y) ? offering(picture.whereAt(x, y)) : null)
    },
    (_kind, { entry }) => dropped(entry, drag.preview.value?.x ?? 0, drag.preview.value?.y ?? 0),
    (kind, x, y) => {
      const type = canvas()
      const now = session()
      return type && now && overPicture(x, y) ? type.refusal(kind, picture.whereAt(x, y), now) : null
    },
  )
  const plus = useInsertionPlus(() => picture.reading.value?.points ?? [], () => {
    const kind = drag.preview.value?.kind
    return drag.dragging.value && kind
      ? (point) => Boolean(menuAt({ place: null, point })?.entries.some((one) => one.kind === kind)) : null
  }, focused)

  /** During a Shapes drag the insertion points are the only drop targets; with none drawn yet, the paper is. */
  const dropWhere = (x: number, y: number): CanvasWhere | null => {
    if (!overPicture(x, y)) return null
    const at = picture.toPicture(x, y)
    const points = picture.reading.value?.points ?? []
    if (!points.length) return { place: null, point: null }
    const point = plus.dropAt(at.x, at.y)
    return point ? { place: null, point } : null
  }

  const track = (event: PointerEvent) => {
    const at = picture.toPicture(event.clientX, event.clientY)
    plus.track(at.x, at.y)
  }

  return { drag, plus, track, overPicture, target: computed(() => drag.target.value?.where.point ?? null) }
}
