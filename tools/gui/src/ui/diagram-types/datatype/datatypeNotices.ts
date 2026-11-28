/**
 * What the data-type picture alone does not say (DT-26, Q29): a field with no type — one left untyped when the
 * classifier typing it was deleted — reads `artifact_id` with no type, and an amber "untyped" tag beside its row says
 * so until it is typed. Save is not blocked by it: an untyped attribute is valid (E336 skips it).
 */
import type { PictureReading } from '../../../domain/canvasPicture'
import type { CanvasNotice, CanvasSession } from '../../lib/structureCanvases'
import { classifiersOf, rowCollection, rowsOf } from './datatypeContent'

/** How far right of its card a row's tag stands. */
const BESIDE = 4

export const datatypeNotices = (reading: PictureReading, session: CanvasSession): readonly CanvasNotice[] =>
  classifiersOf(session.content).filter((card) => rowCollection(card) === 'attributes').flatMap((card) => {
    const box = reading.places.find((place) => place.node === card.id)?.box
    return box ? rowsOf(session.content, card).flatMap((row, index): CanvasNotice[] => {
      const top = reading.points.find((point) => point.id === `${card.id}:${index}`)
      return !row.type && top ? [{ x: box.x + box.width + BESIDE, y: top.y, text: `${row.name} untyped`,
        tone: 'warn' }] : []
    }) : []
  })
