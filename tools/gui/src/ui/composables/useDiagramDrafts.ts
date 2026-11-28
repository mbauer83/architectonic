/**
 * Which drawings on a diagram page are drafts (sketch 03·4, D19, Q17), in both modes. In edit mode the
 * canvas marks them itself (`CanvasDraftMarks`), from the shapes this returns. In view mode the picture
 * is the rendered one, so the same quiet "d" is written into it here, once per draft by its drawing's
 * top right corner — the page's own mark on the picture it shows, never part of what is rendered for a
 * download — and the reader announces the element as a draft (`useDiagramPageReader`).
 */
import { computed, watch, type Ref } from 'vue'
import type { DiagramContext } from '../../domain'
import { stableConnectionId, stableEntityId } from '../../domain/artifactId'
import { DRAFT_STATUS, draftAliases } from '../../domain/layout/canvasComposition'
import type { Extent } from '../../domain/layout/geometry'
import { drawnExtentOf, pictureExtentOf } from '../lib/svgExtent'
import type { DiagramEditing } from './useDiagramEditing'

const SVG = 'http://www.w3.org/2000/svg'
const MARK = 'data-draft-mark'
/** How far in from the corner the mark sits, and how tall and wide its one glyph is, in the picture's own units. */
const INSET = 4
const SIZE = 9
const GLYPH_WIDTH = 6

/** Where a mark is written: its anchor point, and which end of the glyph that point is. */
export interface MarkPlace { readonly x: number; readonly y: number; readonly anchor: 'start' | 'end' }

const boxOf = (place: MarkPlace): Extent => {
  const left = place.anchor === 'end' ? place.x - GLYPH_WIDTH : place.x
  return { left, top: place.y - SIZE, right: left + GLYPH_WIDTH, bottom: place.y }
}

/** How much of *box* the *texts* cover, as area. */
const coveredBy = (box: Extent, texts: readonly Extent[]): number => texts.reduce((area, text) =>
  area + Math.max(0, Math.min(box.right, text.right) - Math.max(box.left, text.left))
    * Math.max(0, Math.min(box.bottom, text.bottom) - Math.max(box.top, text.top)), 0)

/**
 * Where an element drawn over *drawing* carries its mark: inside its top right corner (closer to the top
 * where a label reaches the usual place), else just outside
 * it to the right, else just above that corner — the first that covers none of the picture's *texts*, and
 * where every one would, the one covering least. The mark is the page's quiet aside; it never sits on a word.
 */
export const draftMarkPlace = (drawing: Extent, texts: readonly Extent[]): MarkPlace => {
  const places: readonly MarkPlace[] = [
    { x: drawing.right - INSET, y: drawing.top + INSET + SIZE, anchor: 'end' },
    { x: drawing.right - INSET, y: drawing.top + INSET / 2 + SIZE, anchor: 'end' },
    { x: drawing.right + INSET, y: drawing.top + SIZE, anchor: 'start' },
    { x: drawing.right, y: drawing.top - 2, anchor: 'end' },
  ]
  const cover = (place: MarkPlace) => coveredBy(boxOf(place), texts)
  return places.find((place) => cover(place) === 0)
    ?? places.reduce((best, place) => (cover(place) < cover(best) ? place : best))
}

/** Every text a picture draws, by where it is: what a mark keeps off. */
const textsOf = (picture: SVGSVGElement): Extent[] =>
  [...picture.querySelectorAll(`text:not([${MARK}])`)].flatMap((text) => pictureExtentOf(text) ?? [])

const pictureOf = (drawing: Element): SVGSVGElement | null =>
  drawing instanceof SVGElement ? drawing.ownerSVGElement : null

/**
 * Write the mark into the drawing of each draft in *nodes*, after taking out any written before: one per
 * element, by all of its drawings together. An activity step is drawn as its box and a link per word, and
 * a mark per drawing put a "d" over every word.
 */
const markPicture = (nodes: ReadonlyMap<string, readonly Element[]>, drafts: ReadonlySet<string>): void => {
  const pictures = new Set([...nodes.values()].flat().flatMap((one) => pictureOf(one) ?? []))
  for (const picture of pictures) picture.querySelectorAll(`[${MARK}]`).forEach((mark) => mark.remove())
  const texts = new Map([...pictures].map((picture) => [picture, textsOf(picture)]))
  for (const [id, drawings] of nodes) {
    const first = drawings[0]
    if (!first || !drafts.has(stableEntityId(id))) continue
    const extent = drawnExtentOf(drawings)
    const holder = first.tagName.toLowerCase() === 'g' ? first : first.parentElement
    const picture = pictureOf(first)
    if (!extent || !holder) continue
    const place = draftMarkPlace(extent, (picture && texts.get(picture)) ?? [])
    const mark = document.createElementNS(SVG, 'text')
    mark.setAttribute(MARK, '')
    mark.setAttribute('aria-hidden', 'true')
    mark.setAttribute('x', String(place.x))
    mark.setAttribute('y', String(place.y))
    mark.setAttribute('text-anchor', place.anchor)
    mark.setAttribute('font-size', String(SIZE))
    mark.setAttribute('style', 'fill: var(--paper-rule); font-family: system-ui, sans-serif; pointer-events: none')
    mark.textContent = 'd'
    holder.appendChild(mark)
  }
}

export function useDiagramDrafts(options: {
  context: Ref<DiagramContext | null>
  editing: DiagramEditing
  /** The rendered picture's drawings, by entity id: what view mode marks. */
  nodeElements: Ref<ReadonlyMap<string, readonly Element[]>>
}) {
  const { context, editing, nodeElements } = options
  /** The entities the model holds as drafts, by stable id. */
  const drafts = computed(() => new Set((context.value?.entities ?? [])
    .filter((one) => one.status === DRAFT_STATUS).map((one) => stableEntityId(one.artifact_id))))
  /** The shapes of the edit canvas that draw a draft, by alias: the model's drafts and the session's. */
  const inEdit = computed((): ReadonlySet<string> => {
    const now = context.value
    return now ? draftAliases(now, editing.session.state.value, editing.session.geometry.value) : new Set()
  })
  /** The relations the session would create, by the key the picture draws them under (sketch 03·8). */
  const pendingLines = computed((): ReadonlySet<string> => new Set((editing.session.state.value?.commands ?? [])
    .filter((one) => one.op === 'model.relation.create').map((one) => stableConnectionId(one.artifact_id))))
  watch([nodeElements, drafts], ([nodes, ids]) => markPicture(nodes, ids), { flush: 'post' })
  return { inEdit, pendingLines }
}
