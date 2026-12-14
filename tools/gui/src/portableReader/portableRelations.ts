/**
 * What a reach walks on the picture of a portable file, where that is not every relation the page walks.
 *
 * The file states the relations its diagram's type says the picture draws (`PortableContents`), and the reach
 * walks them as the diagram page does (`pictureReadingOf`). A type whose portable picture leaves some of those
 * undrawn declares which it draws, the way it declares its element map
 * (`registerElementMap`): the reader asks, and never decides
 * by the spelling of a type's name. Which types the reader is built with is `portableTypes`' to say.
 */
import type { ReadingRelation } from '../domain/diagramReading'
import { type DiagramElementMap, type DiagramMapContext, readingLinesOf } from '../ui/lib/diagramViewerExtensions'

/** The relations a reach walks, given the ones the page's reading walks and what the picture's map found. */
export type ReadDrawnRelations = (
  read: readonly ReadingRelation[], context: DiagramMapContext, found: DiagramElementMap,
) => ReadingRelation[]

const drawnRelations = new Map<string, ReadDrawnRelations>()

/** Declare which of the relations the page walks a portable picture of *diagramType* draws. */
export const registerPortableRelations = (diagramType: string, read: ReadDrawnRelations): void => {
  drawnRelations.set(diagramType, read)
}

/** What a reach walks on a portable picture of *diagramType*, where its type declares it; null where it does
 * not, and the picture is read as the diagram page reads it. */
export const declaredPortableRelations = (
  diagramType: string, read: readonly ReadingRelation[], context: DiagramMapContext, found: DiagramElementMap,
): ReadingRelation[] | null => drawnRelations.get(diagramType)?.(read, context, found) ?? null

/** Only the relations the picture draws a line of their own for: a flow drawn into a heading is not walked. */
export const drawnAsLines: ReadDrawnRelations = (read, _context, found) =>
  read.filter((relation) => readingLinesOf(found).has(relation.id))
