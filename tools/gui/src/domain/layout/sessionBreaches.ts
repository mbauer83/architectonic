/**
 * Where a structure canvas marks the layout rules its picture breaks (CC-L3, DT-28): every breach while *Check layout*
 * is on, and otherwise the breaches the last step brought — a card moved over a note is shown as the breach it is
 * when it is made, not only when somebody asks. A breach is marked on each shape it concerns: the places of its
 * records, and the areas of the shapes no record draws (a note against a card). Names no type.
 */
import type { PictureBox, PictureReading } from '../canvasPicture'
import type { DiagramLayoutBreach } from '../schemas/diagramParts'

const identity = (breach: DiagramLayoutBreach): string => `${breach.defect}|${[...breach.nodes].sort().join(',')}`

/** The breaches of `now` that `before` did not have: what the step between them brought. */
export const introducedBreaches = (
  before: readonly DiagramLayoutBreach[], now: readonly DiagramLayoutBreach[],
): readonly DiagramLayoutBreach[] => {
  const had = new Set(before.map(identity))
  return now.filter((breach) => !had.has(identity(breach)))
}

/** The boxes `breaches` are marked on: each record's places on `reading`, and each area no record draws. */
export const breachBoxes = (
  breaches: readonly DiagramLayoutBreach[], reading: PictureReading,
): readonly PictureBox[] => {
  const nodes = new Set(breaches.flatMap((one) => one.nodes))
  return [
    ...reading.places.filter((place) => nodes.has(place.node)).map((place) => place.box),
    ...breaches.flatMap((one) => one.areas.map((area) => ({
      x: area.left, y: area.top, width: area.right - area.left, height: area.bottom - area.top }))),
  ]
}
