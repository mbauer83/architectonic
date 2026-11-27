/**
 * Each diagram type's canvas over its own content (canvas stage 4): how its picture is read, what its menus offer
 * at a place, where its Shapes panel's kinds may be dropped, and the gestures its hint line names.
 *
 * The canvas core names no type (`tests/architecture/test_the_generic_core_names_no_diagram_type.py`): the editor
 * asks `structureCanvasFor(type)` and works with what the type registered from `ui/diagram-types/<type>/`. A type
 * with no registration is not edited on the canvas — its *Edit* keeps opening its editor page — so a type plugs
 * in by registering, without the core being rebuilt.
 */
import type { InsertionPoint, PicturePlace, PictureReading } from '../../domain/canvasPicture'
import type { AddEntry, MintId } from '../../domain/partCommands'
import type { DiagramPartFinding } from '../../domain/schemas/diagramParts'
import type { DiagramStructure } from '../../domain/schemas/diagramStructure'
import type { StructureContent } from '../../domain/structureOffers'

/** Where on the picture a menu is asked for: the node under the pointer, the insertion point, both, or neither. */
export interface CanvasWhere {
  readonly place: PicturePlace | null
  readonly point: InsertionPoint | null
}

/** What a type's canvas is told about the session when it answers. */
export interface CanvasSession {
  readonly content: StructureContent
  readonly structure: DiagramStructure
  readonly findings: readonly DiagramPartFinding[]
  readonly mint: MintId
  /** A kind in the type's own words (its ui-config label). */
  readonly labelOf: (kind: string) => string
}

/** A menu: the heading naming the place, and only what may be done there (owner OD-norefuse). */
export interface CanvasMenu {
  readonly heading: string
  readonly entries: readonly AddEntry[]
}

/** One group of the Shapes panel, as the type groups its kinds. */
export interface CanvasShapeGroup {
  readonly key: string
  readonly heading: string | null
  readonly kinds: readonly string[]
}

export interface StructureCanvas {
  /** The places and insertion points of the picture, or null where it cannot be read (then nothing is offered). */
  readonly read: (svg: Element, content: StructureContent) => PictureReading | null
  /** The menu at a place. */
  readonly menuAt: (where: CanvasWhere, session: CanvasSession) => CanvasMenu
  /** The Shapes panel's groups over the kinds the type declares. */
  readonly shapeGroups: (kinds: readonly string[]) => readonly CanvasShapeGroup[]
  /** Why a dragged kind cannot go where the pointer is: the short text that follows the pointer (OD-refused-drop). */
  readonly refusal: (kind: string, where: CanvasWhere, session: CanvasSession) => string
  /** The line under the canvas naming the type's gestures (CC-L11). */
  readonly hint: string
}

const canvases = new Map<string, StructureCanvas>()

/** Register a type's canvas; the type's extension calls this once. */
export const registerStructureCanvas = (diagramType: string, canvas: StructureCanvas): void => {
  canvases.set(diagramType, canvas)
}

/** A type's canvas, or null where it registered none. */
export const structureCanvasFor = (diagramType: string | null | undefined): StructureCanvas | null =>
  (diagramType ? canvases.get(diagramType) : undefined) ?? null
