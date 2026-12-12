import {
  type DiagramLinkAnchor, type DiagramMapContext, type DiagramElementMap, registerElementMap, sentinelTarget,
} from '../../lib/diagramViewerExtensions'
import { graphvizMapElements } from '../../lib/graphvizElementMapping'
import type { ReadingRelation } from '../../../domain/diagramReading'
import { structureContent } from '../../../domain/structureOffers'
import { drawsAnArrow } from './sequencePicture'

/**
 * Local message ids (authored array order) that actually rendered a message arrow — the canvas's picture reader
 * asks the same (`drawsAnArrow`), so the two cannot disagree about which messages the arrows stand for. A message
 * whose ends do not suit its sort renders as a PUML comment (no `g.message`) and must be skipped, or positional
 * zipping against the DOM would drift out of alignment.
 */
function renderedMessageIds(diagramEntities: Record<string, unknown>): string[] {
  const { _connections: links, ...entities } = diagramEntities
  const content = structureContent(entities, links)
  return content.nodes
    .filter((node) => node.kind === 'message' && drawsAnArrow(node, new Set(content.links
      .filter((link) => link.source === node.id).map((link) => link.connection))))
    .map((node) => node.id)
}

/**
 * Map each rendered message arrow to its message entity's artifact id by DOM order.
 *
 * PlantUML gives message groups no id/attribute tying them back to our local message id, so
 * order is the only reliable signal: the renderer emits `<g class="message">` in the same
 * top-to-bottom order as the `message` array (`_emit_messages_with_groupings`), and the array
 * order is itself the sequence order.
 */
function mapMessageNodes(
  svgRoot: SVGSVGElement,
  ctx: DiagramMapContext,
  nodes: Map<string, Element[]>,
): void {
  const diagramEntities = ctx.diagramEntities
  if (!diagramEntities) return
  const orderedIds = renderedMessageIds(diagramEntities)
  if (!orderedIds.length) return

  const artifactIdByLocalId = new Map<string, string>()
  for (const e of ctx.entities) {
    if (e.artifact_type === 'message' && e.display_alias) artifactIdByLocalId.set(e.display_alias, e.artifact_id)
  }

  const groups = Array.from(svgRoot.querySelectorAll<SVGGElement>('g.message'))
  orderedIds.forEach((localId, i) => {
    const g = groups[i]
    const artifactId = artifactIdByLocalId.get(localId)
    if (!g || !artifactId) return
    const list = nodes.get(artifactId)
    if (list) list.push(g)
    else nodes.set(artifactId, [g])
  })
}

/**
 * Sequence diagrams: lifelines are aliased by their bound entity's (or, if unbound, their own
 * local id's) normalized `display_alias`, so the graphviz default already resolves them via
 * PlantUML's `data-qualified-name` attribute. Messages carry no such anchor and are mapped here
 * by DOM order instead.
 */
export function sequenceMapElements(svgRoot: SVGSVGElement, ctx: DiagramMapContext): DiagramElementMap {
  const { nodes, edges } = graphvizMapElements(svgRoot, ctx)
  mapMessageNodes(svgRoot, ctx, nodes)
  return { nodes, edges }
}

/** A return has no declared ends. Read the participant ids off the message PlantUML drew. */
export function drawnSequenceReturns(ctx: DiagramMapContext, map: DiagramElementMap): ReadingRelation[] {
  const content = structureContent(ctx.diagramEntities, [])
  const returnIds = new Set(content.nodes.filter((node) => node.kind === 'message'
    && node.fields['arrow'] === 'return').map((node) => node.id))
  const participants = new Map<string, string>()
  for (const [id, elements] of map.nodes) {
    for (const element of elements) {
      const uid = element.getAttribute('data-entity-uid')
      if (uid) participants.set(uid, id)
    }
  }
  return ctx.entities.flatMap((message) => {
    if (message.artifact_type !== 'message' || !returnIds.has(message.display_alias)) return []
    const arrow = map.nodes.get(message.artifact_id)?.find((element) => element.classList.contains('message'))
    const source = participants.get(arrow?.getAttribute('data-entity-1') ?? '')
    const target = participants.get(arrow?.getAttribute('data-entity-2') ?? '')
    return source && target ? [{ id: message.artifact_id, source, target, directed: true }] : []
  })
}

/**
 * The references' names (SQ-ref1): the renderer writes a reference that points at a stored diagram as a sentinel
 * link on its name, and nothing else in a sequence picture carries one — so every sentinel anchor opens a diagram.
 */
export const sequenceLinkedDiagrams = (svgRoot: SVGSVGElement): readonly DiagramLinkAnchor[] =>
  [...svgRoot.querySelectorAll<SVGAElement>('a')].flatMap((anchor) => {
    const diagramId = sentinelTarget(anchor)
    return diagramId ? [{ anchor, diagramId, name: anchor.textContent?.trim() ?? diagramId }] : []
  })

/** Declare the sequence element map: for the diagram page and for a portable file's reader alike. */
/**
 * The relations a reach walks on a sequence's portable picture: the messages the file states from one
 * lifeline to another, and the returns the picture draws between two participants.
 */
export const withDrawnSequenceReturns = (
  stated: readonly ReadingRelation[], ctx: DiagramMapContext, map: DiagramElementMap,
): ReadingRelation[] => {
  const ids = new Set(stated.map((relation) => relation.id))
  return [...stated, ...drawnSequenceReturns(ctx, map).filter((relation) => !ids.has(relation.id))]
}

export const registerSequenceElementMap = (): void => registerElementMap('sequence', sequenceMapElements)
