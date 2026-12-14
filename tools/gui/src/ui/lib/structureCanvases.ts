/**
 * Each diagram type's canvas over its own content (canvas stage 4): how its picture is read, what its menus offer
 * at a place, where its Shapes panel's kinds may be dropped, and the gestures its hint line names.
 *
 * The canvas core names no type (`tests/architecture/test_the_generic_core_names_no_diagram_type.py`): the editor
 * asks `structureCanvasFor(type)` and works with what the type registered from `ui/diagram-types/<type>/`. A type
 * with no registration is not edited on the canvas — its *Edit* keeps opening its editor page — so a type plugs
 * in by registering, without the core being rebuilt.
 */
import type { ModelService } from '../../application/ModelService'
import type { InsertionPoint, PictureBox, PicturePlace, PictureReading } from '../../domain/canvasPicture'
import type { LinkedDiagram, MenuFollow } from '../../domain/canvasMenu'
import type { AddEntry, MintId } from '../../domain/partCommands'
import type { DeclaredKind, InPlaceNaming, PropertiesSheet } from '../../domain/canvasProperties'
import type { LayoutStep } from '../../domain/layout/sessionLayout'
import type { Handle } from '../../domain/layout/canvasArrangement'
import type { PartCommand } from '../../ports/diagramWriteBodies'
import type { DiagramDrawnLine, DiagramPartFinding } from '../../domain/schemas/diagramParts'
import type { DiagramStructure } from '../../domain/schemas/diagramStructure'
import type { StructureContent } from '../../domain/structureOffers'
import type { CreateWays } from './canvasCreateHint'

/** Where on the picture a menu is asked for: the node under the pointer, the insertion point, both, or neither. */
export interface CanvasWhere {
  readonly place: PicturePlace | null
  readonly point: InsertionPoint | null
  /** Where a press began on the stub of a loose end a deletion left (AC-26): that node, whose drag reconnects it. */
  readonly looseEnd?: string
  /** Where a press began on a resize handle the selection shows (DT-28): the node it sizes, and which handle. */
  readonly handle?: Omit<CanvasHandle, 'at'>
}

/**
 * A resize handle the selection shows on a type laid out freely (DT-28): the node it sizes, which of its handles, and
 * where on the picture it sits. The canvas draws it a fixed size on screen, as ArchiMate's are, so it can be taken at
 * any zoom.
 */
export interface CanvasHandle {
  readonly node: string
  readonly handle: Handle
  readonly at: PicturePoint
}

/** What a type's canvas is told about the session when it answers. */
export interface CanvasSession {
  readonly content: StructureContent
  readonly structure: DiagramStructure
  readonly findings: readonly DiagramPartFinding[]
  readonly mint: MintId
  /** A kind in the type's own words (its ui-config label). */
  readonly labelOf: (kind: string) => string
  /** What the declaration serves about a kind: its properties, and what it may represent. */
  readonly declared: (kind: string) => DeclaredKind
  /** Whether a diagram id is a new diagram the session creates at Save (SQ-26), not a stored one yet. */
  readonly isNewDiagram: (id: string) => boolean
  /** The primitive types the type's served UI config names (a field's `String`, `Integer`, …); empty where none. */
  readonly primitives: readonly string[]
  /** What the rules of `codes` would warn of for each entry's step, taken on top of the session (AC-17), in the
   * entries' order: one server call judging them all; null where nothing. */
  readonly judge?: (entries: readonly AddEntry[], codes: readonly string[]) => Promise<readonly (string | null)[]>
  /** Each line of the picture as the server drew it, with the route its layout states, on a type laid out freely
   * (DT-28); none on any other. */
  readonly lines?: readonly DiagramDrawnLine[]
}

/** An arrow key, as the canvas passes it on: focus moves along it, `Alt` with it reorders (CC-K5, SQ-29). */
export type CanvasArrow = 'ArrowLeft' | 'ArrowRight' | 'ArrowUp' | 'ArrowDown'

/** What moving a node one step proposes: its commands and the words saying where it goes, or why it cannot. */
export type CanvasStep =
  | { readonly commands: readonly PartCommand[]; readonly says: string; readonly layout?: LayoutStep }
  | { readonly refused: string }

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
  /** What the panel calls a kind that is not a declared kind of its own (a classifier's kind, a field). */
  readonly labels?: Readonly<Record<string, string>>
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
  /** The nodes in reading order, as `Tab` visits them (CC-K8); a type may put the picture's "+"s among them (AC-10). */
  readonly order: (session: CanvasSession, reading: PictureReading | null) => readonly string[]
  /** The node an arrow key moves the focus to from `node`, or null where there is none that way. */
  readonly neighbour: (node: string, arrow: CanvasArrow, session: CanvasSession) => string | null
  /** Moving `node` one step along the arrow (`Alt`+arrow, CC-K5), or null where that axis is not its own. */
  readonly step: (node: string, arrow: CanvasArrow, session: CanvasSession) => CanvasStep | null
  /** The menu for several selected nodes, or null where nothing may be done to them together; a type laid out
   * freely arranges them from where `reading` draws them (align, distribute). */
  readonly selectionMenu: (nodes: readonly string[], session: CanvasSession, reading?: PictureReading | null)
    => CanvasMenu | null
  /** The menu `N` opens at a node: what may be added after or beside it (CC-K1, SQ-10). */
  readonly newAt: (node: string, session: CanvasSession) => CanvasMenu
  /** Why a key that acts on the selection does nothing there ("X has nothing open to close"); null to say nothing. */
  readonly keyRefusal: (key: string, nodes: readonly string[], session: CanvasSession) => string | null
  /** The Properties panel for one selected node (CC-L8). */
  readonly properties: (node: string, session: CanvasSession) => PropertiesSheet | null
  /** Naming a node in place (SQ-2, `F2`), or null where it has no name to type. */
  readonly naming: (node: string, session: CanvasSession) => InPlaceNaming | null
  /** A drag pressed at a place of the picture (moving a part, drawing a connection), or null where none starts;
   * `selected` is what is selected, so a press on one of several selected shapes may move them all (DT-28). */
  readonly pressAt: (where: CanvasWhere, at: PicturePoint, reading: PictureReading, session: CanvasSession,
    selected?: readonly string[]) => CanvasGesture | null
  /** The tags the type pins to its picture as it now stands. */
  readonly notices: (reading: PictureReading, session: CanvasSession) => readonly CanvasNotice[]
  /** The stored diagram a node opens (a reference, owner OD-ref): opened explicitly in edit mode. */
  readonly linkOf: (node: string, session: CanvasSession) => LinkedDiagram | null
  /**
   * The parts inside a node, in order, that `Enter` goes into (a card's rows, DT-27), each with what is said on
   * arriving ("In Artifact, field 1 of 5: artifact_id"); none where it holds none. A part is selected, walked with the
   * arrows, moved with `Alt`+arrows and offered its menu by `neighbour`, `step` and `menuAt` like any node.
   */
  readonly inside?: (node: string, session: CanvasSession) => readonly CanvasPart[]
  /** The node a part is inside (`Esc` goes back out to it); null where `id` is no part. */
  readonly outside?: (id: string, session: CanvasSession) => string | null
  /** What the type reads from the service once the canvas opens on `diagram`, beyond the session (a catalogue). */
  readonly opens?: (service: ModelService, diagram: string) => Promise<void>
  /**
   * An arrow on a node of a type laid out freely: the node moved one grid step that way (DT-28, as ArchiMate's
   * arrows do), or null where the arrow walks to a neighbour instead (a row inside a card).
   */
  readonly nudge?: (node: string, arrow: CanvasArrow, session: CanvasSession, reading: PictureReading) =>
    CanvasStep | null
  /** The handles the selection shows on a type laid out freely (a card's resize handles, DT-28); none where none. */
  readonly handles?: (selected: readonly string[], reading: PictureReading, session: CanvasSession)
    => readonly CanvasHandle[]
}

/** A part inside a node, as `Enter` goes into it: its id, and what is said on arriving at it. */
export interface CanvasPart {
  readonly id: string
  readonly says: string
}

/** A point of the picture (picture units). */
export interface PicturePoint { readonly x: number; readonly y: number }

/**
 * What a drag draws over the picture while it is under way (picture units): a ghost arrow or a slot marker (an
 * axis-aligned line), the target outlined, a zone shaded, a part dimmed, a part carried where it would go — outlined as
 * a selected part is, so a move reads at the selection's contrast.
 */
export type GestureMark =
  | { readonly line: { readonly x1: number; readonly y1: number; readonly x2: number; readonly y2: number }
    readonly tone: 'ghost' | 'slot' }
  | { readonly box: PictureBox; readonly tone: 'target' | 'zone' | 'dim' | 'breach' | 'carried' }
  | { readonly handle: CanvasHandle; readonly tone: 'handle' }

/**
 * What a drag means where the pointer is: the words of its tag, what it draws, and what releasing there does — or,
 * refused, the short text that follows the pointer (OD-refused-drop). Null: nothing is meant there (no text).
 */
export type GestureAt =
  | { readonly says: string; readonly marks: readonly GestureMark[]
    readonly release: { readonly commands: readonly PartCommand[]; readonly layout?: LayoutStep }
      | { readonly follow: MenuFollow } }
  | { readonly refused: string; readonly marks: readonly GestureMark[] }

/**
 * A short tag the type pins to its picture (picture units): what the picture alone does not say ("open"), or a
 * button doing what its menu offers right where it applies ("+ case" beside a switch, AC-13).
 */
export type CanvasNotice =
  | { readonly x: number; readonly y: number; readonly text: string; readonly tone: 'warn' }
  | { readonly x: number; readonly y: number; readonly text: string; readonly tone: 'act'
    readonly entry: AddEntry }

/** A drag begun on the picture: what it means wherever the pointer goes. */
export interface CanvasGesture {
  readonly over: (where: CanvasWhere, at: PicturePoint) => GestureAt | null
  /** The cursor where the drag would start, for a drag that resizes (a bar's foot, a fragment's edge, a card's
   * handle); else none. */
  readonly cursor?: 'ns-resize' | 'ew-resize' | 'nwse-resize'
}

const canvases = new Map<string, StructureCanvas>()

/** Register a type's canvas; the type's extension calls this once. */
export const registerStructureCanvas = (diagramType: string, canvas: StructureCanvas): void => {
  canvases.set(diagramType, canvas)
}

/** A type's canvas, or null where it registered none. */
export const structureCanvasFor = (diagramType: string | null | undefined): StructureCanvas | null =>
  (diagramType ? canvases.get(diagramType) : undefined) ?? null

/** Every structure canvas creates by the same openers (CC-B5): right-click, the keys at the selection, the hover
 *  "+", and the Shapes panel. */
export const STRUCTURE_CREATES: CreateWays = { keys: ['N', 'Shift+F10'], plus: true, shapes: true }
