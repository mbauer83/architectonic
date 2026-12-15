import type { Component } from 'vue'
import type { DiagramConnection, DiagramContextEntity } from '../../domain'
import { graphvizMapElements } from './graphvizElementMapping'

/**
 * Viewer-side diagram-type extension registry.
 *
 * Mirrors `diagramAuthoringExtensions` but for the read-only diagram viewer: a diagram type
 * may contribute selectable *sub-parts* of an entity node (e.g. a classifier's attribute rows)
 * plus a sidebar panel that renders the selected sub-part's detail. This keeps all diagram-type
 * knowledge inside `ui/diagram-types/<type>/`; the generic viewer only knows "a type may make
 * node sub-parts selectable and supply a detail component", never what a classifier or an
 * attribute is.
 */
export interface ViewerSubPartContext {
  /** Resolved entity id of the node (its `data-entity-id`). */
  entityId: string
  /** The SVG `<g>` element for this entity. */
  node: SVGGElement
  /** Raw `diagram-entities` frontmatter — shape is owned by the diagram type. */
  diagramEntities: Record<string, unknown>
  /** Aborted when interactivity is re-attached; use to scope event listeners. */
  signal: AbortSignal
  /**
   * Select a sub-part. `detail` is opaque to the viewer and handed to `detailComponent` as
   * `detail`. `elements` are the SVG nodes that make up the sub-part (e.g. an attribute row's
   * glyph and label); the viewer toggles a generic selected-highlight class on them.
   */
  onSelect: (detail: unknown, elements?: Element[]) => void
}

/** What a map reads of a drawn element: its id and type, and the alias the picture names it by. */
export type MappedEntity = Pick<DiagramContextEntity, 'artifact_id' | 'artifact_type' | 'display_alias'>

/** What a map reads of a drawn relation: its id and the aliases of its two ends. */
export type MappedConnection = Pick<DiagramConnection, 'artifact_id' | 'source_alias' | 'target_alias'>

/** Inputs a `MapElements` implementation needs to resolve SVG elements to model artifacts. */
export interface DiagramMapContext {
  entities: ReadonlyArray<MappedEntity>
  connections: ReadonlyArray<MappedConnection>
  /**
   * Raw `diagram-entities` frontmatter, for types whose renderer gives no per-element SVG
   * anchor and must instead match DOM order against the authored array order (e.g. sequence
   * messages). Omitted by default — only extensions that need authored order read it.
   */
  diagramEntities?: Record<string, unknown>
}

/**
 * SVG-element↔artifact mapping for a rendered diagram. One-to-many from the start: an
 * artifact_id key may resolve to several SVG elements (a model entity occurring more than once
 * in one view — see WU-B3). Selection highlights every mapped element; clicking any of them
 * selects the artifact.
 */
export interface DiagramElementMap {
  nodes: Map<string, Element[]>
  edges: Map<string, Element[]>
  /**
   * The lines of the relations a reading walks that no stated connection is: an activity's flow from an arm's
   * end, drawn in the place of the merge edge the arm falls through to (`drawnActivityFlows`). Keyed by the
   * reading's id for it; the same lines are the merge edge's in `edges`, which is what selecting one selects.
   */
  walked?: Map<string, Element[]>
  /**
   * The group a press selects each relation by, where its type draws its relations as loose strokes the map
   * gathered into one (an activity's flows, `gatherFlowLines`); keyed as `edges`, which keeps the strokes
   * themselves for a reading to fade and light. A type whose relations are drawn as groups has none.
   */
  lines?: Map<string, SVGGElement>
  /**
   * What the picture draws that is no relation's — an activity's line from its start, into a stop it implies.
   * Nothing selects it and no reading reaches it; a reading fades it with everything else it does not reach.
   */
  ink?: Element[]
}

/** An anchor of a rendered picture that opens another stored diagram (a sequence reference's name, OD-ref). */
export interface DiagramLinkAnchor {
  readonly anchor: SVGAElement
  readonly diagramId: string
  readonly name: string
}

export interface DiagramViewerExtension {
  /** Attach click handlers to selectable sub-parts within an entity node. */
  attachNodeSubParts: (ctx: ViewerSubPartContext) => void
  /** Sidebar component for a selected sub-part. Receives `detail` (the `onSelect` payload); emits `close`. */
  detailComponent: Component
  /**
   * Optional sidebar section rendered inside the generic selected-entity panel for this diagram
   * type — the modular home for diagram-type-specific entity meta-information (e.g. a datatype
   * classifier's role/provenance/note/tags), so the generic sidebar never learns what a classifier
   * is. Receives `{ entity, entityId }`; emits `save` with an opaque metadata patch the view
   * persists. Omitted by types that add nothing to the generic panel.
   */
  entityDetailSection?: Component
  /** The anchors that open another stored diagram; the view makes each an ordinary in-app link (SQ-ref1). */
  linkedDiagrams?: (svgRoot: SVGSVGElement) => readonly DiagramLinkAnchor[]
}

const registry = new Map<string, DiagramViewerExtension>()

export const registerViewerExtension = (diagramType: string, ext: DiagramViewerExtension): void => {
  registry.set(diagramType, ext)
}

export const lookupViewerExtension = (
  diagramType: string | null | undefined,
): DiagramViewerExtension | undefined => (diagramType ? registry.get(diagramType) : undefined)

/** Maps a rendered diagram's SVG to the artifacts it draws. */
export type MapElements = (svgRoot: SVGSVGElement, ctx: DiagramMapContext) => DiagramElementMap

/**
 * The element maps diagram types declare, apart from the viewer extensions: a map is all a page needs to
 * read a picture, and a page without Vue — a portable file's reader — reads pictures too. Types whose SVG
 * follows graphviz/PlantUML's default id/attribute conventions declare none; `graphvizMapElements` is then
 * the default implementation of this contract rather than special-cased logic inside a view.
 */
const elementMaps = new Map<string, MapElements>()

export const registerElementMap = (diagramType: string, map: MapElements): void => {
  elementMaps.set(diagramType, map)
}

/** The lines of every relation a reading of *map*'s picture can walk: the stated connections' and the walked. */
export const readingLinesOf = (map: Pick<DiagramElementMap, 'edges' | 'walked'>): Map<string, Element[]> =>
  (map.walked?.size ? new Map([...map.edges, ...map.walked]) : map.edges)

/** What a press selects each relation by: its groups in *map*, or the group its loose strokes were gathered in. */
export const selectionLinesOf = (map: Pick<DiagramElementMap, 'edges' | 'lines'>): Map<string, Element[]> =>
  (map.lines?.size
    ? new Map([...map.edges, ...[...map.lines].map(([id, group]): [string, Element[]] => [id, [group]])])
    : map.edges)

/** The element map of a picture of *diagramType*: its type's own where it declares one, else the default. */
export const resolveElementMap = (
  diagramType: string | null | undefined,
  svgRoot: SVGSVGElement,
  ctx: DiagramMapContext,
): DiagramElementMap => {
  const declared = diagramType ? elementMaps.get(diagramType) : undefined
  return declared ? declared(svgRoot, ctx) : graphvizMapElements(svgRoot, ctx)
}

const SENTINEL = 'arch://'

/**
 * What a sentinel link names — the `<a href="arch://…">` PlantUML draws for the renderers' `[[arch://id label]]`
 * (`src/infrastructure/rendering/sentinel_links.py`) — or null where the anchor is not one. The picture's one
 * reading of it, whichever type drew it.
 */
export const sentinelTarget = (anchor: Element): string | null => {
  const href = anchor.getAttribute('href') ?? ''
  return href.startsWith(SENTINEL) && href.length > SENTINEL.length ? href.slice(SENTINEL.length) : null
}

/**
 * Some `MapElements` implementations (e.g. activity's sentinel `[[arch://…]]` links) return a
 * real `<a>` as the selectable representative. Once the viewer has read its `href` to build the
 * map and attached its own click listener, the anchor's native navigation must be disarmed —
 * `preventDefault` alone only covers a plain left-click; a middle-click/new-tab or drag-to-bookmark
 * bypasses the `click` handler entirely and would try to launch the unregistered `arch:` scheme.
 */
export const neutralizeSentinelLink = (a: SVGAElement): void => {
  a.removeAttribute('href')
  a.removeAttributeNS('http://www.w3.org/1999/xlink', 'href')
  a.removeAttribute('target')
}
