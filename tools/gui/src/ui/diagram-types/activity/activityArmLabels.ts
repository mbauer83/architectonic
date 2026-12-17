/**
 * Which drawn flow each arm label belongs to. A decision's arm label ("yes", "no") and a switch's case label are
 * drawn beside the line of their arm and fade with it.
 *
 * PlantUML draws a label word by word, each word its own `<text>`, and wraps a long one onto lines set directly
 * below. One word within reach of a line makes the label that line's, and the label is taken whole: the words
 * set beside it, and the lines wrapped below or above it, in the same size. A note's text is no label, however near
 * a line its note is set: PlantUML draws a note as a filled path, its folded sheet, around its text.
 */
import { pathPoints, type PictureBox } from '../../../domain/canvasPicture'
import { shapeBoxOf } from '../../lib/svgShapeBox'

/** How far from its line PlantUML sets an arm's label: beside it, a few units off. */
const ARM_LABEL_REACH = 12
/** How far apart PlantUML sets two words of one label: the width of a space, with room for rounding. */
const WORD_GAP = 6
/** How far below a label's line the next one it wraps onto is set, in lines of its height. */
const LINE_STEP = 1.5

type Label = { element: Element, box: PictureBox, size: string }

/** A route a flow is drawn along: the boxes of its strokes. */
export interface ArmRoute { readonly route: ReadonlySet<{ readonly box: PictureBox }> }

/** The sheets of the notes a picture draws: each filled path's box. A line is a path too, but never filled. */
const noteSheets = (svg: Element): PictureBox[] => [...svg.querySelectorAll('path')].flatMap((path) => {
  const fill = path.getAttribute('fill')
  const points = pathPoints(path.getAttribute('d') ?? '')
  if (!fill || fill === 'none' || points.length === 0) return []
  const xs = points.map(([x]) => x)
  const ys = points.map(([, y]) => y)
  const [x, y] = [Math.min(...xs), Math.min(...ys)]
  return [{ x, y, width: Math.max(...xs) - x, height: Math.max(...ys) - y }]
})

const within = (box: PictureBox, sheet: PictureBox): boolean => box.x >= sheet.x && box.y >= sheet.y
  && box.x + box.width <= sheet.x + sheet.width && box.y + box.height <= sheet.y + sheet.height

/** The texts drawn for no step and on no note: a step's label, a lane header and a grouping title are its link's, or
 * its shape's. */
const armLabels = (svg: Element, named: ReadonlySet<Element>): Label[] => {
  const sheets = noteSheets(svg)
  return [...svg.querySelectorAll('text')].flatMap((element) => {
    if (element.closest('a') || named.has(element)) return []
    const box = shapeBoxOf(element)
    return box && !sheets.some((sheet) => within(box, sheet))
      ? [{ element, box, size: element.getAttribute('font-size') ?? '' }]
      : []
  })
}

/** The gap between two boxes, 0 where they meet or overlap. */
const gap = (one: PictureBox, other: PictureBox): number => Math.hypot(
  Math.max(0, one.x - (other.x + other.width), other.x - (one.x + one.width)),
  Math.max(0, one.y - (other.y + other.height), other.y - (one.y + one.height)))

/** The route whose line *label* is set beside, within `ARM_LABEL_REACH`; none where no line is that near. */
const nearestRoute = <Route extends ArmRoute>(label: Label, routes: readonly Route[]): Route | undefined => {
  let best: { route: Route, distance: number } | undefined
  for (const route of routes) {
    for (const segment of route.route) {
      const distance = gap(label.box, segment.box)
      if (distance <= ARM_LABEL_REACH && (!best || distance < best.distance)) best = { route, distance }
    }
  }
  return best?.route
}

/** Whether *word* is drawn as part of the same label as *other*: the next word on its line, or a line it wraps to. */
const sameLabel = (word: Label, other: Label): boolean => {
  if (word.size !== other.size) return false
  const rise = Math.abs(word.box.y - other.box.y)
  if (rise < 1) return gap(word.box, other.box) <= WORD_GAP
  const overlaps = word.box.x < other.box.x + other.box.width && other.box.x < word.box.x + word.box.width
  return overlaps && rise <= Math.max(word.box.height, other.box.height) * LINE_STEP
}

/** Each arm label's texts, with the route of the line it is set beside; texts beside no line are left out. */
export const armLabelsOf = <Route extends ArmRoute>(svg: Element, named: ReadonlySet<Element>,
  routes: readonly Route[]): ReadonlyMap<Element, Route> => {
  const labels = armLabels(svg, named)
  const owner = new Map<Label, Route>()
  for (const label of labels) {
    const route = nearestRoute(label, routes)
    if (route) owner.set(label, route)
  }
  // A label is whole: each word joins the label of a word beside it, until no more join.
  for (let joined = true; joined;) {
    joined = false
    for (const label of labels) {
      if (owner.has(label)) continue
      const beside = [...owner].find(([other]) => sameLabel(label, other))
      if (beside) {
        owner.set(label, beside[1])
        joined = true
      }
    }
  }
  return new Map([...owner].map(([label, route]) => [label.element, route]))
}
