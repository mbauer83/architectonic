/**
 * Where a read sequence picture draws its heads, stems, messages and fragments (picture units), for the drags that
 * start on them (`sequenceGestures`, `sequenceEdgeDrags`): each lifeline's head and stem and its centre line, each
 * drawn message and the height its arrow runs at, and the outer bounds of the lifelines.
 */
import type { PictureBox, PictureReading } from '../../../domain/canvasPicture'
import type { StructureNode } from '../../../domain/structureOffers'
import type { CanvasSession } from '../../lib/structureCanvases'
import { lifelinesOf, messagesOf } from './sequenceContent'

export interface Head {
  readonly node: StructureNode
  readonly head: PictureBox
  readonly stem: PictureBox
  readonly x: number
}
export interface Drawn { readonly node: StructureNode; readonly box: PictureBox; readonly y: number }

export interface Geometry {
  readonly heads: readonly Head[]
  readonly messages: readonly Drawn[]
  readonly boxes: (node: string) => readonly PictureBox[]
  readonly left: number
  readonly right: number
  readonly top: number
  readonly bottom: number
}

/** Where the reading draws each head and each message. */
export const geometry = (reading: PictureReading, session: CanvasSession): Geometry => {
  const boxes = (node: string) => reading.places.filter((place) => place.node === node).map((place) => place.box)
  const heads = lifelinesOf(session.content).flatMap((node): Head[] => {
    const [head, stem] = boxes(node.id)
    return head && stem ? [{ node, head, stem, x: head.x + head.width / 2 }] : []
  })
  const messages = messagesOf(session.content).flatMap((node): Drawn[] => {
    const [box] = boxes(node.id)
    return box ? [{ node, box, y: box.y + box.height }] : []
  })
  return {
    heads, messages, boxes,
    left: Math.min(...heads.map((one) => one.head.x)),
    right: Math.max(...heads.map((one) => one.head.x + one.head.width)),
    top: Math.min(...heads.map((one) => one.stem.y)),
    bottom: Math.max(...heads.map((one) => one.stem.y + one.stem.height)),
  }
}

export const quoted = (text: string): string => `‘${text.length > 28 ? `${text.slice(0, 27)}…` : text}’`
