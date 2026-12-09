/**
 * Reading a data-type diagram's picture for the canvas (canvas stage 4a): where each card (classifier), package and
 * n-ary diamond is drawn, where each relation runs, and the insertion points on a card's row boundaries — from the top
 * of its field compartment to its bottom edge.
 *
 * PlantUML marks a classifier with `g.entity` and a package with `g.cluster` (an empty one, drawn as a folder, with
 * `g.entity`), each named by `data-qualified-name`,
 * whose last segment is the alias the renderer gives the node (`_` + its id,
 * `src/diagram_types/datatype/_relations.py`).
 * A relation is a `g.link` whose path is named by its two aliases — `<a>-<b>` for a plain line, `<a>-to-<b>` with
 * a head, `-backto-` where PlantUML draws it reversed (an alias holds no `-`).
 * An n-ary diamond is a filled polygon outside every group, drawn in declaration order. A card's field
 * compartment lies between its first two separator lines; its rows divide that height evenly.
 */
import {
  type InsertionPoint, type PictureBox, type PicturePlace, type PictureReading, pathPoints,
} from '../../../domain/canvasPicture'
import { type StructureContent, type StructureNode, structureContent } from '../../../domain/structureOffers'
import { CLASSIFIER, NARY, PACKAGE, nameOf, rowCollection, rowRef, rowsOf } from './datatypeContent'
import { type DiagramElementMap, type DiagramMapContext, registerElementMap } from '../../lib/diagramViewerExtensions'
import { shapeBoxOf } from '../../lib/svgShapeBox'

/** How far around a relation's line a pointer still means the relation. */
const LINE_REACH = 4

export const aliasOf = (id: string): string => `_${id.replace(/[^A-Za-z0-9_]/g, '_')}`

const number = (element: Element, name: string): number => Number(element.getAttribute(name) ?? NaN)

/** The coordinates a path or polygon passes through, as pairs (a path's by `pathPoints`, its arcs' radii aside). */
const pairsOf = (element: Element): readonly (readonly [number, number])[] => {
  if (element.tagName.toLowerCase() !== 'polygon') return pathPoints(element.getAttribute('d') ?? '')
  const numbers = (element.getAttribute('points')?.match(/-?\d+(?:\.\d+)?/g) ?? []).map(Number)
  return Array.from({ length: Math.floor(numbers.length / 2) }, (_, index) =>
    [numbers[2 * index], numbers[2 * index + 1]] as const)
}

const boxAround = (pairs: readonly (readonly [number, number])[], pad = 0): PictureBox | null => {
  if (!pairs.length) return null
  const xs = pairs.map(([x]) => x)
  const ys = pairs.map(([, y]) => y)
  const [left, top] = [Math.min(...xs) - pad, Math.min(...ys) - pad]
  return { x: left, y: top, width: Math.max(...xs) + pad - left, height: Math.max(...ys) + pad - top }
}

const rectOf = (group: Element): PictureBox | null => {
  const rect = group.querySelector('rect')
  return rect ? shapeBoxOf(rect) : null
}

/** Groups by the alias their qualified name ends in. */
const byAlias = (svg: Element, selector: string): ReadonlyMap<string, Element> =>
  new Map([...svg.querySelectorAll(selector)].map((group) =>
    [(group.getAttribute('data-qualified-name') ?? '').split('.').pop() ?? '', group]))

/** The field compartment's top and bottom: the card's first two horizontal separator lines. */
const compartmentOf = (group: Element): { readonly top: number; readonly bottom: number } | null => {
  const ys = [...group.querySelectorAll('line')].filter((line) => number(line, 'y1') === number(line, 'y2'))
    .map((line) => number(line, 'y1')).sort((a, b) => a - b)
  return ys.length >= 2 ? { top: ys[0], bottom: ys[1] } : null
}

/** How much room a card keeps round its text, beside what PlantUML set: the margin its rows have at the right. */
const MARGIN = 6

/**
 * The smallest a card may be sized to (DT-28): as wide as its widest text with the margin, and as tall as its last
 * dividing line with the empty compartment PlantUML draws below it — the room its rows need. The server draws a card
 * no smaller than PlantUML drew it, whatever is asked.
 */
const leastOf = (group: Element, box: PictureBox): { readonly width: number; readonly height: number } => {
  const rights = [...group.querySelectorAll('text')].map((text) => number(text, 'x') + number(text, 'textLength'))
    .filter(Number.isFinite)
  const lines = [...group.querySelectorAll('line')].map((line) => number(line, 'y1')).filter(Number.isFinite)
  return { width: Math.ceil(Math.max(box.x, ...rights) + MARGIN - box.x),
    height: Math.ceil(Math.max(box.y, ...lines) + 2 * MARGIN - box.y) }
}

/** The "+" points on a card's row boundaries: before each row, and after the last at the bottom edge. */
const rowPoints = (content: StructureContent, node: StructureNode, group: Element): InsertionPoint[] => {
  const box = rectOf(group)
  const compartment = compartmentOf(group)
  if (!box || !compartment || rowCollection(node) === null) return []
  const rows = rowsOf(content, node)
  const step = (compartment.bottom - compartment.top) / Math.max(rows.length, 1)
  const name = nameOf(node)
  return Array.from({ length: rows.length + 1 }, (_, index) => ({
    id: `${node.id}:${index}`, x: box.x, container: node.id, at: { index },
    y: rows.length === 0 ? compartment.bottom : compartment.top + index * step,
    heading: index === 0 ? `Inside ${name}, at the top` : `Inside ${name}, after ‘${rows[index - 1].name}’`,
  }))
}

/** Each row of a card as a part of its own (DT-16, DT-27): between the row boundaries, the card's width. */
const rowParts = (content: StructureContent, node: StructureNode, points: readonly InsertionPoint[],
  box: PictureBox): PicturePlace[] => {
  const rows = rowsOf(content, node)
  return rows.flatMap((row, index): PicturePlace[] => {
    const [top, bottom] = [points[index]?.y, points[index + 1]?.y]
    return top !== undefined && bottom !== undefined && bottom > top
      ? [{ node: rowRef(node.id, row.id), kind: 'row',
        box: { x: box.x, y: top, width: box.width, height: bottom - top } }]
      : []
  })
}

/** The relation each link group draws: the first not yet read whose two ends its path names, either way round. */
const relationGroups = <Link extends { readonly id: string, readonly source: string, readonly target: string }>(
  svg: Element, links: readonly Link[],
) => {
  const read = new Set<string>()
  return [...svg.querySelectorAll('g.link')].flatMap((group) => {
    const path = group.querySelector('path')
    const ends = /^(_\w+)-(?:(?:back)?to-)?(_\w+)$/.exec(path?.getAttribute('id') ?? '')
    const link = ends ? links.find((one) => !read.has(one.id)
      && [aliasOf(one.source), aliasOf(one.target)].sort().join() === [ends[1], ends[2]].sort().join()) : undefined
    if (!path || !link) return []
    read.add(link.id)
    return [{ link, group, path }]
  })
}

const relationPlaces = (svg: Element, content: StructureContent): PicturePlace[] =>
  relationGroups(svg, content.links).flatMap(({ link, path }) => {
    const pairs = pairsOf(path)
    return pairs.slice(1).flatMap((pair, index) => {
      const box = boxAround([pairs[index], pair], LINE_REACH)
      return box ? [{ node: link.id, kind: link.connection, box }] : []
    })
  })

/** The n-ary diamonds: filled polygons outside every group, in the order the associations are declared. */
const diamondShapes = (svg: Element): Element[] =>
  [...svg.querySelectorAll('polygon')].filter((polygon) =>
    polygon.closest('g.entity, g.link, g.cluster') === null && polygon.getAttribute('fill') !== 'none')

const diamondPlaces = (svg: Element, content: StructureContent): PicturePlace[] => {
  const diamonds = diamondShapes(svg)
  return content.nodes.filter((node) => node.kind === NARY).flatMap((node, index) => {
    const box = diamonds[index] ? boxAround(pairsOf(diamonds[index])) : null
    return box ? [{ node: node.id, kind: NARY, box }] : []
  })
}

export function datatypeMapElements(svg: SVGSVGElement, context: DiagramMapContext): DiagramElementMap {
  const entities = byAlias(svg, 'g.entity')
  const clusters = byAlias(svg, 'g.cluster')
  const diamonds = diamondShapes(svg)
  const content = structureContent(context.diagramEntities, [])
  const diamondIds = content.nodes.filter((node) => node.kind === NARY).map((node) => node.id)
  const nodes = new Map<string, Element[]>()
  for (const entity of context.entities) {
    const alias = aliasOf(entity.display_alias)
    const shape = entity.artifact_type === NARY ? diamonds[diamondIds.indexOf(entity.display_alias)]
      : clusters.get(alias) ?? entities.get(alias)
    if (shape) nodes.set(entity.artifact_id, [shape])
  }
  const links = context.connections.flatMap(({ artifact_id, source_alias, target_alias }) =>
    source_alias && target_alias ? [{ id: artifact_id, source: source_alias, target: target_alias }] : [])
  const edges = new Map(relationGroups(svg, links).map(({ link, group }) => [link.id, [group]]))
  return { nodes, edges }
}

export const registerDatatypeElementMap = (): void => registerElementMap('datatype', datatypeMapElements)

/**
 * The places and insertion points of a data-type picture, or null where a classifier or package it holds is not
 * drawn: the canvas then offers nothing it could not place.
 */
export const readDatatypePicture = (svg: Element, content: StructureContent): PictureReading | null => {
  const entities = byAlias(svg, 'g.entity')
  const clusters = byAlias(svg, 'g.cluster')
  const places: PicturePlace[] = []
  const points: InsertionPoint[] = []
  const parts: PicturePlace[] = []
  for (const node of content.nodes) {
    if (node.kind !== CLASSIFIER && node.kind !== PACKAGE) continue
    // A package holding nothing is drawn as a folder of its own (`g.entity`), not as a frame round its members.
    const group = node.kind === CLASSIFIER ? entities.get(aliasOf(node.id))
      : clusters.get(aliasOf(node.id)) ?? entities.get(aliasOf(node.id))
    const box = group ? (node.kind === CLASSIFIER ? rectOf(group) : boxAround(pairsOf(group.querySelector('path')
      ?? group))) : null
    if (!group || !box) return null
    places.push({ node: node.id, kind: node.kind, box, ...(node.kind === CLASSIFIER ? { least: leastOf(group, box) }
      : {}) })
    const rows = node.kind === CLASSIFIER ? rowPoints(content, node, group) : []
    points.push(...rows)
    parts.push(...rowParts(content, node, rows, box))
  }
  return { places: [...places, ...diamondPlaces(svg, content), ...relationPlaces(svg, content)], points, parts }
}
