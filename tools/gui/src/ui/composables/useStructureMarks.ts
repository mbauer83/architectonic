/**
 * What a structure canvas marks over its picture beside the selection's outlines: what a drag under way means (the
 * type's marks), the place a Shapes drag would drop into (CC-B6), where the picture breaks a layout rule — every
 * breach while *Check layout* is on, else what the last step brought (CC-L3, DT-28) — and, while nothing is dragged,
 * the handles the selection shows on a type laid out freely (a card's resize handles). Names no type.
 */
import { computed } from 'vue'
import type { PictureBox, PictureReading } from '../../domain/canvasPicture'
import type { DiagramLayoutBreach } from '../../domain/schemas/diagramParts'
import { breachBoxes } from '../../domain/layout/sessionBreaches'
import type { CanvasSession, GestureAt, GestureMark, StructureCanvas } from '../lib/structureCanvases'

interface Sources {
  readonly reading: () => PictureReading | null
  readonly canvas: () => StructureCanvas | null
  readonly session: () => CanvasSession | null
  readonly selected: () => readonly string[]
  readonly breaches: () => readonly DiagramLayoutBreach[]
  /** What the drag under way means; null while nothing is dragged. */
  readonly meaning: () => GestureAt | null
  /** Where a Shapes drag would drop, outlined; null where nowhere. */
  readonly dropping: () => PictureBox | null
}

export function useStructureMarks(sources: Sources) {
  return computed((): readonly GestureMark[] => {
    const reading = sources.reading()
    const meaning = sources.meaning()
    const dropping = sources.dropping()
    const type = sources.canvas()
    const session = sources.session()
    const handles = meaning === null && reading && session && type?.handles
      ? type.handles(sources.selected(), reading, session) : []
    return [
      ...(meaning?.marks ?? []),
      ...(dropping ? [{ box: dropping, tone: 'target' as const }] : []),
      ...(reading ? breachBoxes(sources.breaches(), reading).map((box) => ({ box, tone: 'breach' as const })) : []),
      ...handles.map((handle) => ({ handle, tone: 'handle' as const })),
    ]
  })
}
