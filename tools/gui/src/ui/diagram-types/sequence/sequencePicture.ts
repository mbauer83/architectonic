/**
 * Reading a sequence diagram's picture for the canvas (canvas stage 4b): where each lifeline's head and stem and
 * each message are drawn, and the insertion points between them — between two heads, and on each stem between two
 * messages.
 *
 * PlantUML marks a participant's head and stem with `data-entity-uid` (`part1`, `part2`, … in declaration order,
 * which is the lifeline array's order) and each message arrow with `g.message` in drawing order, which is the
 * message array's order for the messages that draw an arrow. A picture that does not hold exactly one head per
 * lifeline and one arrow per drawn message is not read at all (`null`): the canvas offers nothing it cannot place.
 */
import type {
  InsertionPoint, PictureBox, PicturePlace, PictureReading,
} from '../../../domain/canvasPicture'
import type { StructureContent, StructureNode } from '../../../domain/structureOffers'
import { readAnnotations } from './sequenceAnnotations'

const LIFELINE = 'lifeline'
const MESSAGE = 'message'
/** How far beyond the outer heads the outer insertion points sit, and below the last message the last slot. */
const MARGIN = 28
const AFTER_LAST = 22

const number = (element: Element, name: string): number => Number(element.getAttribute(name) ?? NaN)

/** The box an SVG shape is drawn in, from its own attributes (no layout engine needed to read a picture). */
const boxOf = (element: Element): PictureBox | null => {
  switch (element.tagName.toLowerCase()) {
    case 'rect': return { x: number(element, 'x'), y: number(element, 'y'),
      width: number(element, 'width'), height: number(element, 'height') }
    case 'ellipse': return { x: number(element, 'cx') - number(element, 'rx'),
      y: number(element, 'cy') - number(element, 'ry'), width: 2 * number(element, 'rx'),
      height: 2 * number(element, 'ry') }
    case 'line': {
      const [x1, x2, y1, y2] = ['x1', 'x2', 'y1', 'y2'].map((name) => number(element, name))
      return { x: Math.min(x1, x2), y: Math.min(y1, y2), width: Math.abs(x2 - x1), height: Math.abs(y2 - y1) }
    }
    case 'text': {
      const size = Number(element.getAttribute('font-size') ?? 13)
      return { x: number(element, 'x'), y: number(element, 'y') - size, width: number(element, 'textLength'),
        height: size + 3 }
    }
    default: return null
  }
}

const union = (boxes: readonly PictureBox[]): PictureBox | null => {
  const real = boxes.filter((box) => [box.x, box.y, box.width, box.height].every(Number.isFinite))
  if (!real.length) return null
  const left = Math.min(...real.map((box) => box.x))
  const top = Math.min(...real.map((box) => box.y))
  const right = Math.max(...real.map((box) => box.x + box.width))
  const bottom = Math.max(...real.map((box) => box.y + box.height))
  return { x: left, y: top, width: right - left, height: bottom - top }
}

const drawnBox = (group: Element, selector = 'rect, ellipse, line, text'): PictureBox | null =>
  union([...group.querySelectorAll(selector)].flatMap((shape) => boxOf(shape) ?? []))

const uidOrder = (group: Element): number => Number((group.getAttribute('data-entity-uid') ?? '').replace(/\D/g, ''))

const byUid = (svg: Element, selector: string): Element[] =>
  [...svg.querySelectorAll(selector)].sort((a, b) => uidOrder(a) - uidOrder(b))

/** The ends a message states, by connection. */
const endsOf = (content: StructureContent, message: string): ReadonlySet<string> =>
  new Set(content.links.filter((link) => link.source === message).map((link) => link.connection))

/**
 * Whether a message draws an arrow: a `return` always, a lost message with its sender, a found one with its
 * receiver, any other with both ends — as the renderer draws them (`src/diagram_types/sequence/_messages.py`).
 */
export const drawsAnArrow = (message: StructureNode, ends: ReadonlySet<string>): boolean => {
  switch (message.fields['arrow']) {
    case 'return': return true
    case 'lost': return ends.has('seq-from')
    case 'found': return ends.has('seq-to')
    default: return ends.has('seq-from') && ends.has('seq-to')
  }
}

/** A node's words: its label, else its id. */
export const nameOf = (node: StructureNode): string => {
  const label = node.fields['label']
  return typeof label === 'string' && label.trim() ? label : node.id
}

const quoted = (text: string): string => `‘${text.length > 28 ? `${text.slice(0, 27)}…` : text}’`

interface Lifeline { readonly node: StructureNode; readonly head: PictureBox; readonly stem: PictureBox }
interface Message { readonly node: StructureNode; readonly box: PictureBox; readonly y: number }

const headPoints = (lifelines: readonly Lifeline[]): InsertionPoint[] => lifelines.length === 0 ? [] :
  Array.from({ length: lifelines.length + 1 }, (_, index): InsertionPoint => {
    const left = lifelines[index - 1]
    const right = lifelines[index]
    const x = !left ? right.head.x - MARGIN : !right ? left.head.x + left.head.width + MARGIN
      : (left.head.x + left.head.width + right.head.x) / 2
    const heading = !left ? `Left of ${nameOf(right.node)}` : !right ? `Right of ${nameOf(left.node)}`
      : `Between ${nameOf(left.node)} and ${nameOf(right.node)}`
    const y = (left ?? right).head.y + (left ?? right).head.height / 2
    return { id: `head-gap-${index}`, x, y, container: null, at: { index }, heading }
  })

const stemPoints = (lifelines: readonly Lifeline[], messages: readonly Message[]): InsertionPoint[] =>
  lifelines.flatMap((lifeline) => Array.from({ length: messages.length + 1 }, (_, slot): InsertionPoint => {
    const before = messages[slot - 1]
    const after = messages[slot]
    const top = lifeline.stem.y
    const bottom = lifeline.stem.y + lifeline.stem.height
    const y = !before ? (top + (after?.y ?? top + 2 * AFTER_LAST)) / 2
      : !after ? Math.min(before.y + AFTER_LAST, bottom - 4) : (before.y + after.y) / 2
    const name = nameOf(lifeline.node)
    return {
      id: `stem-${lifeline.node.id}-${slot}`, x: lifeline.stem.x + lifeline.stem.width / 2, y,
      container: lifeline.node.id, at: before ? { after: before.node.id } : { index: 0 },
      heading: before ? `${name}, after ${quoted(nameOf(before.node))}` : name,
    }
  }))

const readLifelines = (svg: Element, nodes: readonly StructureNode[]): Lifeline[] | null => {
  const heads = byUid(svg, 'g.participant-head')
  const stems = byUid(svg, 'g.participant-lifeline')
  if (heads.length !== nodes.length || stems.length !== nodes.length) return null
  const read = nodes.map((node, index) => {
    const head = drawnBox(heads[index])
    const stem = drawnBox(stems[index], 'line')
    return head && stem ? { node, head, stem } : null
  })
  return read.every((one): one is Lifeline => one !== null) ? read : null
}

const readMessages = (svg: Element, content: StructureContent): Message[] | null => {
  const drawn = content.nodes.filter((node) => node.kind === MESSAGE && drawsAnArrow(node, endsOf(content, node.id)))
  const arrows = [...svg.querySelectorAll('g.message')]
  if (arrows.length !== drawn.length) return null
  const read = drawn.map((node, index) => {
    const lines = drawnBox(arrows[index], 'line')
    const box = drawnBox(arrows[index])
    return lines && box ? { node, box, y: lines.y + lines.height } : null
  })
  return read.every((one): one is Message => one !== null) ? read : null
}

/** The places and insertion points of a sequence picture, or null where the picture cannot be read. */
export const readSequencePicture = (svg: Element, content: StructureContent): PictureReading | null => {
  const lifelines = readLifelines(svg, content.nodes.filter((node) => node.kind === LIFELINE))
  const messages = readMessages(svg, content)
  if (lifelines === null || messages === null) return null
  const places: PicturePlace[] = [
    ...lifelines.flatMap((one) => [
      { node: one.node.id, kind: LIFELINE, box: one.head },
      { node: one.node.id, kind: LIFELINE, box: { ...one.stem, x: one.stem.x - 8, width: one.stem.width + 16 } },
    ]),
    ...messages.map((one) => ({ node: one.node.id, kind: MESSAGE, box: one.box })),
    ...readAnnotations(svg, content),
  ]
  return { places, points: [...headPoints(lifelines), ...stemPoints(lifelines, messages)] }
}
