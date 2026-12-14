/**
 * What a reach walks on a diagram's picture: the relations, and the elements a walk does not pass.
 *
 * On most pictures that is what the diagram states as relations between the elements it draws — every one
 * of them, or the connection kinds its type says a reach follows (`ReadingOffer.follows`). A type whose
 * picture is read another way declares its own reading here, from its own module, the way it declares its
 * element map (`registerElementMap`): the reader asks, and never decides by the spelling of a type's name.
 */
import type { ReadingRelation } from '../../domain/diagramReading'
import type { ReadingOffer } from '../../domain/schemas/diagram-types'

/** A connection as a reading is made from it: its ends, its kind, and the id the picture finds it by. */
export interface ReadConnection {
  readonly artifact_id: string
  readonly source: string
  readonly target: string
  readonly conn_type: string
}

/** What a reading is made from: what the diagram draws and states, as the diagram page holds it. */
export interface PictureReadingSource {
  readonly entities: ReadonlyArray<{
    readonly artifact_id: string
    readonly artifact_type: string
    readonly display_alias: string
  }>
  readonly connections: readonly ReadConnection[]
  /** The diagram's own content, for a type whose reading depends on the order it is stated in. */
  readonly diagramEntities?: Readonly<Record<string, unknown>>
  /** The connection types without a direction, followed either way. */
  readonly undirected: ReadonlySet<string>
}

export interface PictureReading {
  readonly relations: readonly ReadingRelation[]
  /** Elements a walk arrives at and does not go on from (`reachOf`). */
  readonly ends: ReadonlySet<string>
}

/** How a type reads its pictures, given what the diagram states and the reading its type offers. */
export type ReadPicture = (source: PictureReadingSource, offer: ReadingOffer | null | undefined) => PictureReading

const readings = new Map<string, ReadPicture>()

/** Declare how pictures of *diagramType* are read; without one, by the relations the diagram states. */
export const registerPictureReading = (diagramType: string, read: ReadPicture): void => {
  readings.set(diagramType, read)
}

const NO_ENDS: ReadonlySet<string> = new Set()

/** The relations the diagram states, each with whether its type has a direction — those *follows* names, or all. */
export const statedRelations = (source: PictureReadingSource, follows: readonly string[] | null): PictureReading => ({
  relations: source.connections
    .filter((connection) => follows === null || follows.includes(connection.conn_type))
    .map((connection) => ({
      id: connection.artifact_id, source: connection.source, target: connection.target,
      directed: !source.undirected.has(connection.conn_type),
    })),
  ends: NO_ENDS,
})

/** What a reach walks on a picture of *diagramType*, which offers *offer*. */
export const pictureReadingOf = (
  diagramType: string | null | undefined, source: PictureReadingSource, offer: ReadingOffer | null | undefined,
): PictureReading => {
  const own = diagramType ? readings.get(diagramType) : undefined
  return own ? own(source, offer) : statedRelations(source, offer?.follows ?? null)
}
