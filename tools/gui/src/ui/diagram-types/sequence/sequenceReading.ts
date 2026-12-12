/**
 * How a sequence diagram is read: by what sets off what, in the order it happens.
 *
 * A message is an element of the diagram, placed on the lifeline that sends it and the one that receives it
 * (`seq-from`, `seq-to`). Read as relations, those placements make a lifeline reach every message touching
 * it, whichever way it runs and whenever. What a reader follows is this:
 *
 * - from a lifeline, the messages it sends (outgoing) and the ones it receives (incoming);
 * - from a message, the lifeline it arrives at and the messages that lifeline sends while this message
 *   keeps it active — until it replies, or closes its activation (`deactivate_source`) — and, incoming, the
 *   lifeline that sent it and the message that had made that lifeline active.
 *
 * A lifeline is where such a walk starts or stops, never a way through: going on from one would reach
 * everything it ever sends. A `return`, a lost and a found message state no two ends, and set nothing off.
 */
import { structureContent } from '../../../domain/structureOffers'
import type { ReadingRelation } from '../../../domain/diagramReading'
import {
  type PictureReading, type PictureReadingSource, type ReadPicture, registerPictureReading,
} from '../../lib/pictureReadings'

const MESSAGE = 'message'
const LIFELINE = 'lifeline'
const SENT_BY = 'seq-from'
const RECEIVED_BY = 'seq-to'
/** A reply ends the activation of the lifeline that sends it. */
const REPLY = 'reply'

interface PlacedMessage {
  readonly id: string
  readonly sender: string | undefined
  readonly receiver: string | undefined
  readonly closesSender: boolean
}

/** The diagram's messages in the order it states them, each with the lifelines it runs between. */
const messagesInOrder = (source: PictureReadingSource): PlacedMessage[] => {
  const stated = structureContent(source.diagramEntities ?? {}, []).nodes.filter((node) => node.kind === MESSAGE)
  const drawnAs = new Map(source.entities
    .filter((entity) => entity.artifact_type === MESSAGE).map((entity) => [entity.display_alias, entity.artifact_id]))
  const end = (message: string, kind: string) => source.connections
    .find((connection) => connection.source === message && connection.conn_type === kind)?.target
  return stated.flatMap((node) => {
    const id = drawnAs.get(node.id)
    return id ? [{
      id, sender: end(id, SENT_BY), receiver: end(id, RECEIVED_BY),
      closesSender: node.fields['arrow'] === REPLY || node.fields['deactivate_source'] === true,
    }] : []
  })
}

export const sequenceReading: ReadPicture = (source: PictureReadingSource): PictureReading => {
  const relations: ReadingRelation[] = []
  /** Per lifeline, the messages keeping it active, the latest last. */
  const activeBy = new Map<string, string[]>()
  for (const message of messagesInOrder(source)) {
    const { id, sender, receiver } = message
    if (sender) relations.push({ id: `${sender}>${id}`, source: sender, target: id, directed: true })
    if (receiver) relations.push({ id: `${id}>${receiver}`, source: id, target: receiver, directed: true })
    if (!sender || !receiver) continue
    const cause = activeBy.get(sender)?.at(-1)
    if (cause) relations.push({ id: `${cause}>${id}`, source: cause, target: id, directed: true })
    if (message.closesSender) activeBy.get(sender)?.pop()
    else if (receiver !== sender) activeBy.set(receiver, [...activeBy.get(receiver) ?? [], id])
  }
  const lifelines = source.entities.filter((entity) => entity.artifact_type === LIFELINE)
  // A lifeline bound to a model element is drawn as that element, so an end is whatever a message runs between.
  const ends = new Set([
    ...lifelines.map((entity) => entity.artifact_id),
    ...relations.flatMap((relation) => [relation.source, relation.target]),
  ])
  for (const message of source.entities) if (message.artifact_type === MESSAGE) ends.delete(message.artifact_id)
  return { relations, ends }
}

/** Declare the sequence reading for the diagram page. */
export const registerSequenceReading = (): void => registerPictureReading('sequence', sequenceReading)
