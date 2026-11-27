/**
 * The hover "+" at insertion points (owner OD-pointer, Q33-A, CC-B5): while the pointer moves over the picture only
 * the one point nearest it within reach shows — never all at once; while a kind is dragged from the Shapes panel
 * every point that takes it shows, and they are the only drop targets. Clicking the shown "+" opens the menu at that
 * point.
 *
 * Names no type: the points are what the type's picture reader found.
 */
import { computed, shallowRef } from 'vue'
import { type InsertionPoint, nearestPoint } from '../../domain/canvasPicture'

/** How near (in picture units) the pointer must be for a point's "+" to show on hover. */
export const HOVER_REACH = 26
/** How near a dragged kind must be to a point to be dropped there. */
export const DROP_REACH = 40

/** While a kind is dragged: which points take it. Null while nothing is dragged. */
export type DraggedKind = () => ((point: InsertionPoint) => boolean) | null

export function useInsertionPlus(points: () => readonly InsertionPoint[], dragging: DraggedKind) {
  const hovered = shallowRef<InsertionPoint | null>(null)
  /** Follow the pointer (in picture units). */
  const track = (x: number, y: number) => { hovered.value = nearestPoint(points(), x, y, HOVER_REACH) }
  const clear = () => { hovered.value = null }
  /** The "+"s drawn now: every point that takes the dragged kind during a drag, else the hovered one alone. */
  const shown = computed((): readonly InsertionPoint[] => {
    const takes = dragging()
    return takes ? points().filter(takes) : hovered.value ? [hovered.value] : []
  })
  /** The point a drag would drop on at (x, y): the nearest that takes the dragged kind, within the drop reach. */
  const dropAt = (x: number, y: number): InsertionPoint | null => {
    const takes = dragging()
    return nearestPoint(takes ? points().filter(takes) : points(), x, y, DROP_REACH)
  }
  return { hovered, shown, track, clear, dropAt }
}
