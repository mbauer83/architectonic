/**
 * Reading where a sequence picture draws its fragments, references, notes and boxes (SQ-23, SQ-ref2, SQ-25, SQ-27),
 * so a click selects them and a right-click opens their menus. PlantUML marks none of them: they are drawn as plain
 * shapes after the heads and messages — a fragment as a tab (a five-sided path) then its frame (an unfilled rect), a
 * reference as its frame then its tab and the word "ref", a note as its folded sheet then the fold — except a box,
 * drawn before every lifeline as a filled rect with its name across its top. A box's place is that strip above the
 * heads it frames, so the heads, the stems and the "+" between them stay where they were.
 *
 * Each kind is matched to the content in time order (top to bottom; an outer fragment before the one it holds). A
 * kind whose drawn count does not match the content's is not read at all: it gets no places, so nothing is offered
 * on it, while the heads and messages stay readable.
 */
import type { PictureBox, PicturePlace } from '../../../domain/canvasPicture'
import type { StructureContent, StructureNode } from '../../../domain/structureOffers'
import { lifelinesOf, messagesOf, operandsOf } from './sequenceContent'

/** The corners a path's `d` names, in order. */
const corners = (element: Element): readonly { x: number; y: number }[] =>
  [...(element.getAttribute('d') ?? '').matchAll(/(-?[\d.]+),(-?[\d.]+)/g)]
    .map((match) => ({ x: Number(match[1]), y: Number(match[2]) }))

const spanOf = (points: readonly { x: number; y: number }[]): PictureBox => {
  const xs = points.map((one) => one.x)
  const ys = points.map((one) => one.y)
  return { x: Math.min(...xs), y: Math.min(...ys), width: Math.max(...xs) - Math.min(...xs),
    height: Math.max(...ys) - Math.min(...ys) }
}

const rectBox = (element: Element): PictureBox => ({ x: Number(element.getAttribute('x')),
  y: Number(element.getAttribute('y')), width: Number(element.getAttribute('width')),
  height: Number(element.getAttribute('height')) })

const is = (element: Element | undefined, tag: string): element is Element => element?.tagName.toLowerCase() === tag
const isTab = (element: Element | undefined): element is Element => is(element, 'path') && corners(element).length === 6

interface Drawn { readonly fragments: PictureBox[]; readonly references: PictureBox[]; readonly notes: PictureBox[] }

/** How tall a box's strip is where it has no name drawn across it. */
const UNNAMED_STRIP = 12

/** The strips the boxes are named in, left to right: each filled rect drawn before the first lifeline. */
const drawnBoxes = (svg: Element): readonly PictureBox[] => {
  const shapes = [...(svg.querySelector('g')?.children ?? [])]
  const first = shapes.findIndex((one) => one.classList.contains('participant-lifeline'))
  return shapes.slice(0, first < 0 ? 0 : first).flatMap((shape, index): PictureBox[] => {
    if (!is(shape, 'rect') || shape.getAttribute('fill') === 'none') return []
    const frame = rectBox(shape)
    const name = shapes[index + 1]
    const bottom = is(name, 'text') ? Number(name.getAttribute('y')) + 4 : frame.y + UNNAMED_STRIP
    return [{ ...frame, height: Math.min(frame.height, bottom - frame.y) }]
  }).sort((a, b) => a.x - b.x)
}

/** The shapes drawn outside every head and message, in drawing order, sorted into the three kinds. */
const drawnShapes = (svg: Element): Drawn => {
  const shapes = [...(svg.querySelector('g')?.children ?? [])].filter((one) => one.tagName.toLowerCase() !== 'g')
  const found: Drawn = { fragments: [], references: [], notes: [] }
  shapes.forEach((shape, index) => {
    const [next, after] = [shapes[index + 1], shapes[index + 2]]
    if (isTab(shape) && is(next, 'rect') && next.getAttribute('fill') === 'none') found.fragments.push(rectBox(next))
    else if (is(shape, 'rect') && isTab(next) && is(after, 'text') && after.textContent?.trim() === 'ref') {
      found.references.push(rectBox(shape))
    } else if (isTab(shape) && is(next, 'path') && corners(next).length === 4) found.notes.push(spanOf(corners(shape)))
  })
  return found
}

const operandBounds = (content: StructureContent, node: StructureNode): readonly [number, number] => {
  const order = messagesOf(content).map((one) => one.id)
  const at = operandsOf(node).flatMap((one) => [one['start_message_id'], one['end_message_id']])
    .map((id) => order.indexOf(String(id))).filter((index) => index >= 0)
  return at.length ? [Math.min(...at), Math.max(...at)] : [order.length, order.length]
}

const anchorOf = (content: StructureContent, node: StructureNode): number => {
  const after = messagesOf(content).findIndex((one) => one.id === node.fields['after_message_id'])
  return after < 0 ? messagesOf(content).length : after
}

/** Fragments in drawing order: earliest start first, and the wider of two that start together first. */
const fragmentOrder = (content: StructureContent): readonly StructureNode[] =>
  content.nodes.filter((node) => node.kind === 'grouping').map((node) => ({ node, at: operandBounds(content, node) }))
    .sort((a, b) => a.at[0] - b.at[0] || (b.at[1] - b.at[0]) - (a.at[1] - a.at[0])).map((one) => one.node)

const timeOrder = (content: StructureContent, kind: string): readonly StructureNode[] =>
  content.nodes.filter((node) => node.kind === kind).map((node, index) => ({ node, index,
    at: anchorOf(content, node) })).sort((a, b) => a.at - b.at || a.index - b.index).map((one) => one.node)

/** Boxes left to right, as their first lifeline stands. */
const boxOrder = (content: StructureContent): readonly StructureNode[] => {
  const row = lifelinesOf(content).map((one) => one.id)
  return content.nodes.filter((node) => node.kind === 'participant_box')
    .map((node) => ({ node, at: row.indexOf(String(node.fields['first_lifeline_id'])) }))
    .sort((a, b) => a.at - b.at).map((one) => one.node)
}

const byPlace = (boxes: readonly PictureBox[]): readonly PictureBox[] =>
  [...boxes].sort((a, b) => a.y - b.y || b.height - a.height)

const matched = (nodes: readonly StructureNode[], boxes: readonly PictureBox[]): PicturePlace[] =>
  nodes.length === boxes.length ? nodes.map((node, index) => ({ node: node.id, kind: node.kind, box: boxes[index] }))
    : []

/** The places of the fragments, references, notes and boxes a picture draws, where they can be told apart. */
export const readAnnotations = (svg: Element, content: StructureContent): readonly PicturePlace[] => {
  const drawn = drawnShapes(svg)
  return [
    ...matched(fragmentOrder(content), byPlace(drawn.fragments)),
    ...matched(timeOrder(content, 'interaction_use'), byPlace(drawn.references)),
    ...matched(timeOrder(content, 'note'), byPlace(drawn.notes)),
    ...matched(boxOrder(content), drawnBoxes(svg)),
  ]
}
