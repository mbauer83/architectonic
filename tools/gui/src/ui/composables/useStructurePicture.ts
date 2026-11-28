/**
 * The structure canvas's picture as read (canvas stage 4): after each redraw the type's reader answers its places
 * and insertion points, and this maps the pointer to them — the place under it, and the insertion point it means.
 *
 * Over a place whose box holds insertion points of its own node (a lifeline's stem holds its slots; its head holds
 * none), the point is the nearest of those: a "+" belongs to the place it sits in (owner OD-r2). Over the paper,
 * it is the nearest point in reach. Names no type.
 */
import { nextTick, ref, shallowRef, watch, type Ref } from 'vue'
import {
  type InsertionPoint, type PictureBox, type PictureReading, boxContains, nearestPoint, partAt, pointAt,
} from '../../domain/canvasPicture'
import type { StructureContent } from '../../domain/structureOffers'
import type { CanvasWhere, StructureCanvas } from '../lib/structureCanvases'
import { neutralizeSentinelLink } from '../lib/diagramViewerExtensions'
import { HOVER_REACH } from './useInsertionPlus'

export function useStructurePicture(
  stage: Readonly<Ref<HTMLElement | null>>, canvas: () => StructureCanvas | null,
  drawn: () => { readonly svg: string | null; readonly content: StructureContent },
) {
  const reading = shallowRef<PictureReading | null>(null)
  /** Counts the times the picture was drawn at a new size (a zoom): what is placed over it is placed anew. */
  const measured = ref(0)
  const svgOf = (): SVGSVGElement | null => stage.value?.querySelector('svg') ?? null

  watch(drawn, async () => {
    await nextTick()
    const svg = svgOf()
    const type = canvas()
    // Read before the links are disarmed: a type may find its parts by the sentinel a link carries (activity).
    reading.value = svg && type ? type.read(svg, drawn().content) : null
    // A link drawn in the picture (a reference's name) never navigates here: opening is explicit (OD-ref).
    svg?.querySelectorAll<SVGAElement>('a').forEach(neutralizeSentinelLink)
  }, { immediate: true })

  /** How many screen pixels one picture unit is, and where the picture's origin is on the screen. */
  const frame = () => {
    void measured.value
    const svg = svgOf()
    const box = svg?.getBoundingClientRect()
    const width = svg?.viewBox?.baseVal?.width || box?.width || 1
    return { left: box?.left ?? 0, top: box?.top ?? 0, scale: (box?.width ?? width) / width }
  }
  const toPicture = (clientX: number, clientY: number) => {
    const { left, top, scale } = frame()
    return { x: (clientX - left) / scale, y: (clientY - top) / scale }
  }
  const toClient = (x: number, y: number) => {
    const { left, top, scale } = frame()
    return { x: left + x * scale, y: top + y * scale }
  }
  /** Where a point sits within the stage, for drawing a "+" or a mark over the picture. */
  const toStage = (x: number, y: number) => {
    const client = toClient(x, y)
    const box = stage.value?.getBoundingClientRect()
    return { left: client.x - (box?.left ?? 0) + (stage.value?.scrollLeft ?? 0),
      top: client.y - (box?.top ?? 0) + (stage.value?.scrollTop ?? 0) }
  }

  /** Where a point sits within the stage, as a style. */
  const placed = (x: number, y: number) => {
    const at = toStage(x, y)
    return { left: `${at.left}px`, top: `${at.top}px` }
  }
  /** A box of the picture with `pad` around it, within the stage, as a style. */
  const framed = (box: PictureBox, pad: number) => {
    const from = toStage(box.x, box.y)
    const to = toStage(box.x + box.width, box.y + box.height)
    return { left: `${from.left - pad}px`, top: `${from.top - pad}px`, width: `${to.left - from.left + 2 * pad}px`,
      height: `${to.top - from.top + 2 * pad}px` }
  }

  const pointsIn = (node: string): readonly InsertionPoint[] =>
    reading.value?.points.filter((point) => point.container === node) ?? []

  /** The place and the insertion point under a screen position. */
  const whereAt = (clientX: number, clientY: number): CanvasWhere => {
    const read = reading.value
    if (!read) return { place: null, point: null }
    const { x, y } = toPicture(clientX, clientY)
    const place = pointAt(read, x, y)
    const own = place ? pointsIn(place.node).filter((point) => boxContains(place.box, point.x, point.y)) : []
    const point = place ? (own.length ? nearestPoint(own, x, y, Number.POSITIVE_INFINITY) : null)
      : nearestPoint(read.points, x, y, HOVER_REACH)
    return { place, point }
  }

  /** The part (a card's row) under a screen position, or null. */
  const partUnder = (clientX: number, clientY: number) => {
    const { x, y } = toPicture(clientX, clientY)
    return reading.value ? partAt(reading.value, x, y) : null
  }

  /** Where a menu for a box of the picture opens on the screen: beside it, or at the stage's centre where none. */
  const besideOf = (box: PictureBox | null) => {
    if (box) return toClient(box.x + box.width, box.y + Math.min(box.height, 40))
    const stageBox = stage.value?.getBoundingClientRect()
    return { x: stageBox ? stageBox.left + stageBox.width / 2 : 0,
      y: stageBox ? stageBox.top + stageBox.height / 3 : 0 }
  }

  return { reading, toPicture, toClient, toStage, placed, framed, whereAt, partUnder, besideOf,
    /** The picture was drawn at a new size: place what is over it anew. */
    remeasure: () => { measured.value += 1 } }
}
