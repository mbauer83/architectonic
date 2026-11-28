/**
 * Reading an activity diagram's picture for the canvas (canvas stage 4c): where each lane, step and grouping is drawn,
 * and the insertion points on its flows — a "+" after a step in the step's lane, and, where a flow crosses into
 * another lane or leaves a branch, a "+" before its target in the target's lane (AC-8, owner OD-r2: a "+" inserts in
 * the lane it sits in).
 *
 * PlantUML draws an activity with no group per element. What it does draw is the `[[arch://…]]` sentinel the renderer
 * puts on every step's label, lane header and grouping title (`src/diagram_types/activity/_step_links.py`), read here
 * through the one reader of that link (`sentinelTarget`); a step's shape is the rect or polygon drawn just before its
 * label (as the viewer's mapping reads it), a grouping's box the rect drawn before its title tab. A fork's bar and an
 * end's circle take no link, so they are found by where they are drawn: the first such shape below the step that
 * flows into them. Lanes are the bands between the full-height rules. A picture none of whose sentinels is read is
 * not read at all (`null`).
 */
import type { InsertionPoint, PictureBox, PicturePlace, PictureReading } from '../../../domain/canvasPicture'
import type { StructureContent, StructureNode } from '../../../domain/structureOffers'
import { sentinelTarget } from '../../lib/diagramViewerExtensions'
import { ARMS, LANE, PARTITION, flowsFrom, groupingsOf, laneOf, nameOf, nodeOf, quoted } from './activityContent'
import { pointId } from './activityPoints'

/** How far below a step its "+" sits, and above a target its "before" "+". */
const GAP = 9

const num = (element: Element, name: string): number => Number(element.getAttribute(name) ?? NaN)

const boxOf = (element: Element): PictureBox | null => {
  switch (element.tagName.toLowerCase()) {
    case 'rect': return { x: num(element, 'x'), y: num(element, 'y'), width: num(element, 'width'),
      height: num(element, 'height') }
    case 'polygon': {
      const values = (element.getAttribute('points') ?? '').split(/[\s,]+/).filter(Boolean).map(Number)
      const xs = values.filter((_, index) => index % 2 === 0)
      const ys = values.filter((_, index) => index % 2 === 1)
      return xs.length ? { x: Math.min(...xs), y: Math.min(...ys), width: Math.max(...xs) - Math.min(...xs),
        height: Math.max(...ys) - Math.min(...ys) } : null
    }
    case 'ellipse': return { x: num(element, 'cx') - num(element, 'rx'), y: num(element, 'cy') - num(element, 'ry'),
      width: 2 * num(element, 'rx'), height: 2 * num(element, 'ry') }
    case 'text': {
      const size = Number(element.getAttribute('font-size') ?? 12)
      return { x: num(element, 'x'), y: num(element, 'y') - size, width: num(element, 'textLength'),
        height: size + 3 }
    }
    default: return null
  }
}
const real = (box: PictureBox | null | undefined): box is PictureBox =>
  box != null && [box.x, box.y, box.width, box.height].every(Number.isFinite)
const centre = (box: PictureBox) => ({ x: box.x + box.width / 2, y: box.y + box.height / 2 })
const bottom = (box: PictureBox): number => box.y + box.height
/** Whether `inner` lies inside `outer` and is smaller (a word's box inside its step's shape). */
const within = (inner: PictureBox, outer: PictureBox): boolean => inner.x >= outer.x && inner.y >= outer.y
  && inner.x + inner.width <= outer.x + outer.width && bottom(inner) <= bottom(outer)
  && inner.width * inner.height < outer.width * outer.height

/** The node a sentinel names: by its own id, or by the model element it is bound to. */
const nodeNamed = (content: StructureContent, sentinel: string): StructureNode | null =>
  content.nodes.find((node) => node.id === sentinel) ?? content.nodes.find((node) => node.fields['entity_id']
    === sentinel) ?? null

/** The box a labelled node is drawn in: a step's shape before its label, a grouping's box before its title tab. */
const drawnBox = (anchor: Element, node: StructureNode): PictureBox | null => {
  const before = anchor.previousElementSibling
  const label = boxOf(anchor.querySelector('text') ?? anchor)
  if (node.kind === LANE) return real(label) ? label : null
  const shape = before && ['rect', 'polygon'].includes(before.tagName.toLowerCase()) ? boxOf(before)
    : before?.tagName.toLowerCase() === 'path' && before.previousElementSibling
      ? boxOf(before.previousElementSibling) : null
  return real(shape) ? shape : real(label) ? label : null
}

/** The lanes' bands: between consecutive full-height rules (stroke 1.5), each matched to the header inside it. */
const bands = (svg: Element, headers: readonly PicturePlace[]): PicturePlace[] => {
  const rules = [...svg.querySelectorAll('line')].filter((line) => (line.getAttribute('style') ?? '')
    .includes('stroke-width:1.5') && num(line, 'x1') === num(line, 'x2'))
    .map((line) => ({ x: num(line, 'x1'), top: Math.min(num(line, 'y1'), num(line, 'y2')),
      bottom: Math.max(num(line, 'y1'), num(line, 'y2')) })).sort((a, b) => a.x - b.x)
  return rules.slice(1).flatMap((right, index) => {
    const left = rules[index]
    const header = headers.find((one) => centre(one.box).x > left.x && centre(one.box).x < right.x)
    return header ? [{ node: header.node, kind: LANE,
      box: { x: left.x, y: left.top, width: right.x - left.x, height: left.bottom - left.top } }] : []
  })
}

/** Where an unlabelled node (a fork's bar, an end's circle) is drawn: the first unclaimed shape below what flows in. */
const unlabelled = (
  svg: Element, content: StructureContent, placed: ReadonlyMap<string, PictureBox>,
): PicturePlace[] => {
  const bars = [...svg.querySelectorAll('rect')].filter((rect) => rect.getAttribute('fill') === '#555555')
  const circles = [...svg.querySelectorAll('ellipse')].filter((one) => num(one, 'rx') === 11)
  const claimed = new Set<Element>()
  return content.nodes.filter((node) => node.kind === 'fork' || node.kind === 'end').flatMap((node) => {
    const from = content.links.filter((link) => link.target === node.id).map((link) => placed.get(link.source))
      .filter(real)
    if (!from.length) return []
    const below = Math.max(...from.map(bottom))
    const x = centre(from[0]).x
    const away = (box: PictureBox): number => Math.hypot(centre(box).x - x, box.y - below)
    const shapes = (node.kind === 'fork' ? bars : circles).filter((shape) => !claimed.has(shape))
      .flatMap((shape) => {
        const box = boxOf(shape)
        return real(box) && box.y >= below ? [{ shape, box }] : []
      })
      .sort((a, b) => away(a.box) - away(b.box))
    const found = shapes[0]
    if (!found) return []
    claimed.add(found.shape)
    return [{ node: node.id, kind: node.kind, box: found.box }]
  })
}

/** The "+"s on the flows: after a plain step in its lane; before a target in its own lane where it is entered
 * from another lane or from a branch; after a step that ends a chain; and after a partition, past its box. */
const points = (content: StructureContent, placed: ReadonlyMap<string, PictureBox>,
  groupBoxes: ReadonlyMap<string, PictureBox>, laneName: (lane: string | null) => string): InsertionPoint[] =>
  content.nodes.flatMap((node): InsertionPoint[] => {
    const box = placed.get(node.id)
    const lane = laneOf(content, node.id)
    if (!box || !lane) return []
    const flows = flowsFrom(content, node.id)
    const plain = flows.every((link) => !ARMS.includes(link.connection))
    const name = quoted(nameOf(node))
    const after = (id: string, link: string | null, joins: readonly string[], heading: string, y = bottom(box) + GAP):
      InsertionPoint => ({ id: pointId({ link, after: link ? null : id, lane, joins }), x: centre(box).x, y,
      container: lane, at: { after: id }, heading })
    const inside = groupingsOf(content, node.id)
    const lastOf = inside.filter((group) => flows.every((link) => !groupingsOf(content, link.target).includes(group)))
    const beyond = lastOf.filter((group) => content.nodes.find((one) => one.id === group)?.kind === PARTITION)
      .flatMap((group) => {
        const groupBox = groupBoxes.get(group)
        const flow = flows[0]
        return groupBox && flow && plain ? [{ ...after(node.id, flow.id, inside.filter((one) => one !== group),
          `In ${laneName(lane)}, after ${quoted(nameOf(nodeOf(content, group) ?? node))}`, bottom(groupBox) + GAP),
        id: pointId({ link: flow.id, after: null, lane, joins: inside.filter((one) => one !== group),
          beyond: group }) }]
          : []
      })
    const own = node.kind === 'end' ? [] : !flows.length && plain
      ? [after(node.id, null, inside, `In ${laneName(lane)}, after ${name}`)]
      : plain ? flows.map((link) => after(node.id, link.id, inside.filter((group) =>
        groupingsOf(content, link.target).includes(group) || lastOf.includes(group)),
      `In ${laneName(lane)}, after ${name}`)) : []
    const before = flows.flatMap((link): InsertionPoint[] => {
      const target = placed.get(link.target)
      const targetLane = laneOf(content, link.target)
      if (!target || !targetLane || (plain && targetLane === lane)) return []
      const shared = inside.filter((group) => groupingsOf(content, link.target).includes(group))
      return [{ id: pointId({ link: link.id, after: null, lane: targetLane, joins: shared }), x: centre(target).x,
        y: target.y - GAP, container: targetLane, at: { after: node.id },
        heading: `In ${laneName(targetLane)}, before ${quoted(named(content, link.target))}` }]
    })
    return [...own, ...beyond, ...before]
  })

const named = (content: StructureContent, id: string): string => {
  const node = nodeOf(content, id)
  return node ? nameOf(node) : id
}

/** The places and insertion points of an activity picture, or null where the picture cannot be read. */
export const readActivityPicture = (svg: Element, content: StructureContent): PictureReading | null => {
  const anchored = [...svg.querySelectorAll('a')].flatMap((anchor): PicturePlace[] => {
    const sentinel = sentinelTarget(anchor)
    const node = sentinel === null ? null : nodeNamed(content, sentinel)
    const box = node ? drawnBox(anchor, node) : null
    return node && box ? [{ node: node.id, kind: node.kind, box }] : []
  })
  // A wrapped label is drawn a word per link: the words after the first are inside the shape the first one found.
  const labelled = anchored.filter((place) => !anchored.some((other) => other !== place && other.node === place.node
    && within(place.box, other.box)))
  if (content.nodes.length > 0 && labelled.length === 0) return null
  const headers = labelled.filter((place) => place.kind === LANE)
  const firstBox = new Map<string, PictureBox>()
  labelled.forEach((place) => { if (!firstBox.has(place.node)) firstBox.set(place.node, place.box) })
  const forksAndEnds = unlabelled(svg, content, firstBox)
  forksAndEnds.forEach((place) => firstBox.set(place.node, place.box))
  const groupBoxes = new Map(labelled.filter((place) => groupingsHold(content, place.node))
    .map((place) => [place.node, place.box] as const))
  const laneName = (lane: string | null): string => named(content, lane ?? '')
  return {
    places: [...labelled, ...bands(svg, headers), ...forksAndEnds],
    points: points(content, firstBox, groupBoxes, laneName),
  }
}

const groupingsHold = (content: StructureContent, node: string): boolean =>
  content.links.some((link) => link.source === node && ['step-contains', 'region-contains'].includes(link.connection))
