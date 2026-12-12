/**
 * What a reach walks on the picture of a portable file, where that is not every relation the file states.
 *
 * The file states the relations its diagram's type says the picture draws (`PortableContents`). On most
 * pictures the reach walks what the diagram page walks (`pictureReadingOf`). A type whose portable picture
 * draws them another way declares how they are read off it, the way it declares its element map
 * (`registerElementMap`): the reader asks, and never decides
 * by the spelling of a type's name. Which types the reader is built with is `portableTypes`' to say.
 */
import type { ReadingRelation } from '../domain/diagramReading'
import type { DiagramElementMap, DiagramMapContext } from '../ui/lib/diagramViewerExtensions'

/** The relations a reach walks, given the ones the file states and what the picture's map found. */
export type ReadDrawnRelations = (
  stated: readonly ReadingRelation[], context: DiagramMapContext, found: DiagramElementMap,
) => ReadingRelation[]

const drawnRelations = new Map<string, ReadDrawnRelations>()

/** Declare how the relations of a portable picture of *diagramType* are read off it. */
export const registerPortableRelations = (diagramType: string, read: ReadDrawnRelations): void => {
  drawnRelations.set(diagramType, read)
}

/** What a reach walks on a portable picture of *diagramType*, where its type declares it; null where it does
 * not, and the picture is read as the diagram page reads it. */
export const declaredPortableRelations = (
  diagramType: string, stated: readonly ReadingRelation[], context: DiagramMapContext, found: DiagramElementMap,
): ReadingRelation[] | null => drawnRelations.get(diagramType)?.(stated, context, found) ?? null

/** Only the stated relations the picture draws a line of their own for: a flow drawn into a heading is not walked. */
export const drawnAsLines: ReadDrawnRelations = (stated, _context, found) =>
  stated.filter((relation) => found.edges.has(relation.id))
