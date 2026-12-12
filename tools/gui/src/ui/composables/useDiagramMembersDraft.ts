/**
 * The members of a diagram that is being drawn up before it exists: the entities it takes, each one's drawings,
 * the connections drawn between them, the boxes round them, and the neighbours the model offers beside each.
 *
 * The create form's own state, apart from the form: a diagram started from a page and one started from a
 * canvas's selection are drawn up the same way.
 */
import { computed, ref, type Ref } from 'vue'
import { Effect } from 'effect'
import type { EntityContextConnection, EntityDisplayInfo } from '../../domain'
import type { ModelService } from '../../application/ModelService'
import { relatedEntitiesOf } from '../lib/relatedEntities'
import { useDiagramDrawings } from './useDiagramDrawings'
import { useDiagramGroupings } from './useDiagramGroupings'

export function useDiagramMembersDraft(
  svc: ModelService, diagramType: Ref<string>, viewpointSlug: Ref<string | null>,
  diagramEntities: Ref<Record<string, unknown>>, write: (next: Record<string, unknown>) => void,
) {
  const includedEntities = ref<EntityDisplayInfo[]>([])
  const highlightedEntityIds = ref<Set<string>>(new Set())
  const expandedConnectionEntityIds = ref<Set<string>>(new Set())
  const expandedRelatedEntityIds = ref<Set<string>>(new Set())
  const includedEntityIds = computed(() => new Set(includedEntities.value.map((e) => e.artifact_id)))

  const allModelConns = ref<Map<string, EntityContextConnection>>(new Map())
  const includedConnIds = ref<Set<string>>(new Set())

  const drawings = useDiagramDrawings({
    diagramEntities, write, connections: allModelConns,
    drawnEntityIds: includedEntityIds,
  })
  const { addEntityOccurrence, removeEntityOccurrence, toggleConnectionAt } = drawings

  const {
    groupings: authoredGroupings, candidates: groupingCandidates, forWrite: groupingsForWrite,
    addMember, labelOfDrawing, membersOf, placeBeside,
  } = useDiagramGroupings(includedEntities, diagramEntities)

  const baseRows = computed(() =>
    includedEntities.value.map((entity) => ({
      entity,
      newInclusion: highlightedEntityIds.value.has(entity.artifact_id),
      badgeText: highlightedEntityIds.value.has(entity.artifact_id) ? 'new' : undefined,
      actionKind: 'remove' as const,
      actionTitle: 'Remove entity from diagram',
    })),
  )
  const selectionRows = drawings.rowsFor(baseRows)
  const relatedEntitiesById = computed(() => relatedEntitiesOf(
    includedEntities.value.map((e) => e.artifact_id), includedEntityIds.value, allModelConns.value.values(),
  ))

  const refreshDiscovery = async () => {
    const discovery = await Effect.runPromise(
      svc.discoverDiagramEntities({
        includedEntityIds: includedEntities.value.map((e) => e.artifact_id),
        diagramType: diagramType.value,
        viewpoint: viewpointSlug.value ?? undefined,
        maxHops: 1,
        limit: 20,
      }),
    ).catch(() => null)
    if (!discovery) return
    allModelConns.value = new Map(discovery.candidate_connections.map((conn) => [conn.artifact_id, conn]))
  }

  const addEntity = async (entity: EntityDisplayInfo) => {
    if (includedEntityIds.value.has(entity.artifact_id)) {
      // Picking one the diagram already draws asks for it to be drawn *again* — that is the only
      // thing the choice could mean now the picker no longer hides it, and silently doing nothing
      // was worse than the filtering it replaced.
      addEntityOccurrence(entity)
      return
    }
    includedEntities.value.push(entity)
    highlightedEntityIds.value = new Set(highlightedEntityIds.value).add(entity.artifact_id)
    expandedRelatedEntityIds.value = new Set(expandedRelatedEntityIds.value)
    await refreshDiscovery()
    const nextConnIds = new Set(includedConnIds.value)
    for (const conn of allModelConns.value.values()) {
      const otherId = conn.source === entity.artifact_id ? conn.target : conn.source
      const joins = conn.source === entity.artifact_id || conn.target === entity.artifact_id
      if (joins && includedEntityIds.value.has(otherId)) {
        nextConnIds.add(conn.artifact_id)
      }
    }
    includedConnIds.value = nextConnIds
  }

  /**
   * Put an entity in a box, and connect it to what that box already holds.
   *
   * Which drawing the box gets: the diagram's first one if it does not draw the entity yet, and a new
   * one if it does — a box never silently relocates an instance placed elsewhere. Then the member is
   * wired to the instances *inside* the box rather than to whichever copy sits elsewhere, because a
   * box should read as a unit.
   */
  const onAddMember = async (groupIndex: number, entity: EntityDisplayInfo) => {
    const { memberId, isNew } = drawings.drawingForBox(entity)
    if (isNew) await addEntity(entity)
    addMember(groupIndex, memberId)
    await refreshDiscovery()
    const inThisBox = new Set(membersOf(groupIndex))
    for (const conn of allModelConns.value.values()) {
      const otherId = conn.source === entity.artifact_id ? conn.target
        : conn.target === entity.artifact_id ? conn.source : null
      if (otherId === null) continue
      const theirDrawing = drawings.drawingsOf(otherId).find(
        (id) => inThisBox.has(id ?? otherId) && (id ?? otherId) !== memberId,
      )
      if (theirDrawing === undefined) continue
      const mine = memberId === entity.artifact_id ? null : memberId
      drawings.drawBetween(conn.artifact_id, entity.artifact_id, mine, theirDrawing)
      includedConnIds.value = new Set(includedConnIds.value).add(conn.artifact_id)
    }
  }

  /**
   * From an instance's Related card the neighbour joins *that* drawing — its copy of the cluster, and
   * its box. Reached from inside a box, landing outside it is not what the click offered.
   */
  const addRelatedEntity = async (
    entity: EntityDisplayInfo, viaEntityId: string, occurrenceId: string | null,
  ) => {
    await addEntity(entity)
    placeBeside(occurrenceId ?? viaEntityId, entity.artifact_id)
    if (!occurrenceId) return
    for (const id of drawings.connectionsJoining(entity.artifact_id, viaEntityId)) {
      drawings.drawOnlyAt(id, viaEntityId, occurrenceId)
    }
  }

  const removeEntity = (artifactId: string) => {
    includedEntities.value = includedEntities.value.filter((e) => e.artifact_id !== artifactId)
    const nextHighlighted = new Set(highlightedEntityIds.value)
    nextHighlighted.delete(artifactId)
    highlightedEntityIds.value = nextHighlighted
    const nextExpandedConns = new Set(expandedConnectionEntityIds.value)
    nextExpandedConns.delete(artifactId)
    expandedConnectionEntityIds.value = nextExpandedConns
    const nextExpandedRelated = new Set(expandedRelatedEntityIds.value)
    nextExpandedRelated.delete(artifactId)
    expandedRelatedEntityIds.value = nextExpandedRelated
    const nextConnIds = new Set(includedConnIds.value)
    for (const id of [...nextConnIds]) {
      const c = allModelConns.value.get(id)
      if (c && (c.source === artifactId || c.target === artifactId)) nextConnIds.delete(id)
    }
    includedConnIds.value = nextConnIds
    drawings.forgetEntityDrawings(artifactId)
    void refreshDiscovery()
  }

  const toggleConnections = (entityId: string) => {
    const next = new Set(expandedConnectionEntityIds.value)
    if (next.has(entityId)) next.delete(entityId)
    else next.add(entityId)
    expandedConnectionEntityIds.value = next
  }

  const toggleRelated = (key: string) => {
    const next = new Set(expandedRelatedEntityIds.value)
    if (next.has(key)) next.delete(key)
    else next.add(key)
    expandedRelatedEntityIds.value = next
  }

  const toggleConnection = (id: string, entityId: string, occurrenceId: string | null) => {
    const outcome = toggleConnectionAt(id, entityId, occurrenceId, includedConnIds.value.has(id))
    if (outcome === 'unchanged') return
    const next = new Set(includedConnIds.value)
    if (outcome === 'include') next.add(id)
    else next.delete(id)
    includedConnIds.value = next
  }

  return {
    includedEntities, includedEntityIds, includedConnIds, allModelConns, expandedConnectionEntityIds,
    expandedRelatedEntityIds, selectionRows, relatedEntitiesById, authoredGroupings, groupingCandidates,
    groupingsForWrite, labelOfDrawing, addEntityOccurrence, removeEntityOccurrence, refreshDiscovery, addEntity,
    onAddMember, addRelatedEntity, removeEntity, toggleConnections, toggleRelated, toggleConnection,
  }
}
