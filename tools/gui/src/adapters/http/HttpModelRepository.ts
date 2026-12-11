import { DiagramStructureSchema } from '../../domain/schemas/diagramStructure'
import { apiUrl } from './apiAddress'
import { DiagramPartsPreviewSchema } from '../../domain/schemas/diagramParts'
import { Effect, Schema, Either } from 'effect'
import type { ModelRepository, ListParams, Direction } from '../../ports/ModelRepository'
import { NetworkError } from '../../domain/errors'
import { pageFields } from '../../domain/schemas/page'
import {
  StatsSchema,
  EntityListSchema,
  EntityTaxonomySchema,
  EntityDetailSchema,
  EntityContextSchema,
  ConnectionListResponseSchema,
  DirectNeighborhoodSchema,
  SearchHitSchema,
  ArtifactSearchResultSchema,
  ReferenceSearchResultSchema,
  DiagramListSchema,
  DiagramDetailSchema,
  DiagramTypeSummarySchema,
  DiagramTypeUiConfigSchema,
  DatatypeTypeCatalogSchema,
  DatatypeTypeUsagesSchema,
  AllocatedIdentifierSchema,
  DiagramContextSchema,
  DiagramEntityDiscoverySchema,
  WriteResultSchema,
  ConnectionRemovalSchema,
  SyncDiagramToModelResultSchema,
  DiagramRefListSchema,
  OntologyClassificationSchema,
  OntologyPairSchema,
  EntitySchemaInfoSchema,
  DiagramContextEntitySchema,
  EntityDisplayInfoSchema,
  EntityDisplaySearchResultSchema,
  DiagramPreviewResultSchema,
  DiagramConnectionSchema,
  MatrixConfigSchema,
  MatrixPreviewResultSchema,
  PromotionPlanSchema,
  PromotionResultSchema,
  ServerInfoSchema,
  ModuleSummaryListSchema,
  WriteHelpSchema,
  AuthoringGuidanceSchema,
  ClassificationLevelsResponseSchema,
} from '../../domain/schemas'
import {
  buildUrl, deleteNoContent, deleteReq, entityAddress, fetchEveryPage, fetchJson, fetchJsonNotFound,
  fetchWithTimeout, patchJson, postEveryPage, postJson, putJson,
} from './httpTransport'
import { encodeIdentitySegment } from '../../domain/identitySegments'
import { bodyBelowARestatedTitle } from '../../domain/restatedTitle'
import { parseMarkdown } from '../../application/MarkdownService'
import { documentAndChangeMethods } from './HttpDocumentRepository'
import { enterpriseAdminMethods } from './HttpEnterpriseAdminRepository'
import { viewpointMethods } from './HttpViewpointRepository'
import { scratchpadMethods } from './HttpScratchpadRepository'
import { iconMethods } from './HttpIconRepository'
import { diagramLayoutMethods } from './HttpDiagramLayoutRepository'
import { diagramReadingMethods } from './HttpDiagramReadingRepository'
import { workspaceMethods } from './HttpWorkspaceRepository'
import { stressAnalysisMethods } from './HttpStressAnalysisRepository'
import { candidatePictureMethods } from './HttpCandidatePictureRepository'

// Timeout budgets are no longer set here. Viewpoint execution and the other derived-graph
// routes are classified in `routeTimeoutPolicy`, which the transport and the dev proxy both
// read — a budget passed at the call site could only ever agree with the proxy by coincidence.
let serverInfoPromise: Promise<unknown> | null = null

/** The filters and order of an entity list request — everything but where its page starts. */
const entityFilters = (params: ListParams) => ({
  domain: params.domain, artifact_type: params.artifactType,
  status: params.status, scope: params.scope,
  group: params.group, meta_ontology: params.metaOntology,
  sort: params.sort, order: params.order,
})

// ── Factory ───────────────────────────────────────────────────────────────────

export const makeHttpModelRepository = (): ModelRepository => ({
  getServerInfo: () => Effect.tryPromise({
    try: async () => {
      if (serverInfoPromise === null) {
        serverInfoPromise = fetchWithTimeout(buildUrl('/server-info', undefined, true))
          .then(async (resp) => {
            if (!resp.ok) throw new NetworkError({ status: resp.status, message: resp.statusText })
            return resp.json() as Promise<unknown>
          })
          .catch((e) => {
            serverInfoPromise = null
            throw e
          })
      }
      return await serverInfoPromise
    },
    catch: (e) =>
      e instanceof NetworkError ? e : new NetworkError({ status: 0, message: String(e) }),
  }).pipe(Effect.flatMap(Schema.decodeUnknown(ServerInfoSchema))),
  // The port speaks in modules, not envelopes: three views want the list and none of them wants to
  // know it arrived wrapped. Unwrapping here is what keeps the envelope an HTTP detail.
  listModules: () => fetchJson(buildUrl('/modules'), ModuleSummaryListSchema)
    .pipe(Effect.map((envelope) => envelope.modules)),
  getStats: () => fetchJson(buildUrl('/stats'), StatsSchema),

  listEntities: (params: ListParams = {}) =>
    fetchJson(buildUrl('/entities', {
      ...entityFilters(params), limit: params.limit, cursor: params.cursor,
    }), EntityListSchema),

  listEveryEntity: (params: ListParams = {}) =>
    fetchEveryPage('/entities', entityFilters(params), EntityListSchema),

  listEntityTaxonomy: (params: ListParams = {}) =>
    fetchJson(buildUrl('/entity-taxonomy', {
      scope: params.scope, meta_ontology: params.metaOntology, group: params.group,
    }), EntityTaxonomySchema),

  getEntity: (id: string) =>
    fetchJsonNotFound(entityAddress(id), EntityDetailSchema, id).pipe(
      Effect.flatMap((entity) => {
        if (entity.content_text) {
          // Without this the name appears twice: the detail header states it, and the body's own
          // first heading — which the writer emits so a file read on its own has one — states it
          // again, larger.
          const body = bodyBelowARestatedTitle(entity.content_text, entity.name)
          return parseMarkdown(body, 'model').pipe(
            Effect.map((html) => ({ ...entity, content_html: html })),
          )
        }
        return Effect.succeed({ ...entity })
      }),
    ),

  getEntityContext: (id: string) =>
    fetchJsonNotFound(
      buildUrl(`/entities/${encodeIdentitySegment(id)}/context`), EntityContextSchema, id,
    ).pipe(
      Effect.flatMap((context) => {
        if (context.entity.content_text) {
          const body = bodyBelowARestatedTitle(context.entity.content_text, context.entity.name)
          return parseMarkdown(body, 'model').pipe(
            Effect.map((html) => ({ ...context, entity: { ...context.entity, content_html: html } })),
          )
        }
        return Effect.succeed({ ...context, entity: { ...context.entity } })
      }),
    ),

  getConnections: (entityId: string, direction: Direction = 'any', connType?: string) =>
    fetchEveryPage(
      '/connections', { entity_id: entityId, direction, conn_type: connType }, ConnectionListResponseSchema,
    ).pipe(Effect.map((response) => response.items)),
  getConnectionsAmong: (entityIds: readonly string[]) =>
    postEveryPage(
      '/connections/among', { entity_ids: entityIds }, ConnectionListResponseSchema,
    ).pipe(Effect.map((response) => response.items)),
  getClassificationLevels: () =>
    fetchJson(buildUrl('/ontology/classification-levels'), ClassificationLevelsResponseSchema),
  getNeighbors: (entityId: string, maxHops = 1) =>
    fetchJson(
      entityAddress(entityId, '/neighbors', { max_hops: maxHops }),
      DirectNeighborhoodSchema,
    ).pipe(Effect.map((response) => response.hops)),
  search: (query: string, limit = 20) => {
    const RawSearchResultSchema = Schema.Struct({ query: Schema.String, ...pageFields(Schema.Unknown) })
    const decodeHit = Schema.decodeUnknownEither(SearchHitSchema)
    return fetchJson(buildUrl('/search', { q: query, limit }), RawSearchResultSchema).pipe(
      Effect.map((raw) => ({
        ...raw,
        items: raw.items.flatMap((h) => {
          const result = decodeHit(h)
          if (Either.isLeft(result)) {
            console.warn('[search] skipped unrecognised search hit', h)
            return []
          }
          return [result.right]
        }),
      })),
    )
  },

  artifactSearch: (q, params = {}) =>
    fetchJson(buildUrl('/artifact-search', { q, ...params }), ArtifactSearchResultSchema),

  searchReferenceArtifacts: (params) =>
    fetchJson(buildUrl('/reference-search', {
      q: params.q, kind: params.kind, domains: params.domains?.join(','),
      entity_types: params.entity_types?.join(','), doc_types: params.doc_types?.join(','), limit: params.limit,
    }), ReferenceSearchResultSchema),

  listDiagrams: (
    params: { diagram_type?: string; status?: string; group?: string; scope?: string; stakeholder?: string } = {},
  ) =>
    fetchEveryPage('/diagrams', {
      diagram_type: params.diagram_type, status: params.status, group: params.group, scope: params.scope,
      stakeholder: params.stakeholder,
    }, DiagramListSchema),

  listDiagramTypes: () =>
    fetchJson(buildUrl('/diagram-types'), Schema.Array(DiagramTypeSummarySchema))
      .pipe(Effect.map((arr) => [...arr])),

  getDiagramTypeUiConfig: (type: string) =>
    fetchJsonNotFound(buildUrl(`/diagram-types/${encodeURIComponent(type)}/ui-config`), DiagramTypeUiConfigSchema, type),

  getDiagramTypeStructure: (type: string) =>
    fetchJsonNotFound(buildUrl(`/diagram-types/${encodeURIComponent(type)}/structure`), DiagramStructureSchema, type),

  getDatatypeTypes: (params = {}) =>
    fetchJson(buildUrl('/diagram-types/datatype/types', {
      query: params.query,
      scope: params.scope,
      kind: params.kind,
      limit: params.limit,
      cursor: params.cursor,
      diagram_id: params.diagramId,
    }), DatatypeTypeCatalogSchema),

  getDatatypeTypeUsages: (typeId: string) =>
    fetchEveryPage(
      `/diagram-types/datatype/types/${encodeIdentitySegment(typeId)}/usages`, {}, DatatypeTypeUsagesSchema,
    ),

  allocateDiagramEntityId: (body) =>
    postJson(buildUrl('/identifiers/allocate'), body, AllocatedIdentifierSchema),

  getDiagram: (id: string) =>
    fetchJsonNotFound(buildUrl(`/diagrams/${encodeIdentitySegment(id)}`), DiagramDetailSchema, id),

  getDiagramContext: (id: string) =>
    fetchJsonNotFound(buildUrl(`/diagrams/${encodeIdentitySegment(id)}/context`), DiagramContextSchema, id),

  diagramImageUrl: (filename: string) => apiUrl(`/api/diagram-images/${encodeURIComponent(filename)}`),

  getDiagramRefs: (sourceId: string, targetId: string) =>
    fetchEveryPage(
      '/diagram-refs', { source_id: sourceId, target_id: targetId }, DiagramRefListSchema,
    ).pipe(Effect.map((r) => r.items)),

  addConnection: (body) => postJson(buildUrl('/connections'), body, WriteResultSchema),

  editConnection: (connectionId, body) =>
    patchJson(buildUrl(`/connections/${encodeIdentitySegment(connectionId)}`), body, WriteResultSchema),

  previewRemoveConnection: (connectionId) =>
    deleteReq(
      buildUrl(`/connections/${encodeIdentitySegment(connectionId)}`, { dry_run: true }),
      ConnectionRemovalSchema,
    ),
  removeConnection: (connectionId) =>
    deleteNoContent(
      buildUrl(`/connections/${encodeIdentitySegment(connectionId)}`, { dry_run: false }),
    ),

  manageConnectionAssociations: (connectionId, body) =>
    patchJson(
      buildUrl(`/connections/${encodeIdentitySegment(connectionId)}/associated-entities`),
      body,
      WriteResultSchema,
    ),

  getWriteHelp: () => fetchJson(buildUrl('/write-help'), WriteHelpSchema),

  getOntologyClassification: (sourceType: string) =>
    fetchJson(buildUrl('/ontology/classification', { source_type: sourceType }), OntologyClassificationSchema),
  getOntologyPair: (sourceType: string, targetType: string) =>
    fetchJson(
      buildUrl('/ontology/pairs', { source_type: sourceType, target_type: targetType }),
      OntologyPairSchema,
    ),
  getAuthoringGuidance: (params) =>
    fetchJson(buildUrl('/authoring-guidance', {
      entity_type: params.entityTypes?.length ? params.entityTypes.join(',') : undefined,
      domain: params.domains?.length ? params.domains.join(',') : undefined,
      diagram_type: params.diagramType,
      target: params.target,
    }), AuthoringGuidanceSchema),

  createEntity: (body) => postJson(buildUrl('/entities'), body, WriteResultSchema),

  editEntity: (id, body) =>
    patchJson(buildUrl(`/entities/${encodeIdentitySegment(id)}`), body, WriteResultSchema),
  previewDeleteEntity: (id) =>
    deleteReq(buildUrl(`/entities/${encodeIdentitySegment(id)}`, { dry_run: true }), WriteResultSchema),
  deleteEntity: (id) =>
    deleteNoContent(buildUrl(`/entities/${encodeIdentitySegment(id)}`, { dry_run: false })),

  getEntitySchemata: (artifactType: string, specialization?: string) =>
    fetchJson(
      buildUrl(`/entity-schemata/${encodeIdentitySegment(artifactType)}`, {
        specialization: specialization || undefined,
      }),
      EntitySchemaInfoSchema,
    ),

  // `DiagramContextEntitySchema`, not the list row: this read resolves the alias each entity is
  // drawn under, which is the field the SVG click targets are matched on and which no list read
  // sends.
  getDiagramEntities: (diagramId: string) =>
    fetchEveryPage(
      `/diagrams/${encodeIdentitySegment(diagramId)}/entities`, {},
      Schema.Struct({ items: Schema.Array(DiagramContextEntitySchema), next_cursor: Schema.NullOr(Schema.String) }),
    ).pipe(Effect.map((r) => r.items as import('../../domain').DiagramContextEntity[])),

  getDiagramConnections: (diagramId: string) =>
    fetchEveryPage(
      `/diagrams/${encodeIdentitySegment(diagramId)}/connections`, {},
      Schema.Struct({ items: Schema.Array(DiagramConnectionSchema), next_cursor: Schema.NullOr(Schema.String) }),
    ).pipe(Effect.map((r) => r.items as import('../../domain').DiagramConnection[])),

  getEntityDisplayItem: (artifactId: string) =>
    fetchJson(
      buildUrl(`/entities/${encodeIdentitySegment(artifactId)}/display-item`),
      EntityDisplayInfoSchema,
    ),

  searchEntityDisplay: ({ query, limit = 20, diagramType, domains, entityTypes, keywords, cursor, viewpoint }) =>
    fetchJson(buildUrl('/entity-display-search', {
      q: query, limit, diagram_type: diagramType,
      domains: domains?.join(','), entity_types: entityTypes?.join(','),
      keywords: keywords?.join(','), cursor, viewpoint,
    }), EntityDisplaySearchResultSchema),
  discoverDiagramEntities: ({ includedEntityIds = [], query, diagramType, maxHops = 2, limit = 20, viewpoint }) =>
    fetchJson(buildUrl('/diagram-entity-discovery', {
      q: query, diagram_type: diagramType, max_hops: maxHops, limit,
      included_entity_ids: includedEntityIds.join(','), viewpoint,
    }), DiagramEntityDiscoverySchema),

  previewDiagramParts: (id, body) =>
    postJson(buildUrl(`/diagrams/${encodeIdentitySegment(id)}/parts/preview`), body, DiagramPartsPreviewSchema),
  previewDiagram: (body) =>
    postJson(buildUrl('/diagrams/preview'), body, DiagramPreviewResultSchema),

  createDiagram: (body) => postJson(buildUrl('/diagrams'), body, WriteResultSchema),
  editDiagram: (id, body) =>
    putJson(buildUrl(`/diagrams/${encodeIdentitySegment(id)}`), body, WriteResultSchema),
  patchDiagram: (id, body) =>
    patchJson(buildUrl(`/diagrams/${encodeIdentitySegment(id)}`), body, WriteResultSchema),
  patchDiagramClassifierMetadata: (id, classifierId, body) =>
    patchJson(
      buildUrl(
        `/diagrams/${encodeIdentitySegment(id)}/entities/${encodeIdentitySegment(classifierId)}/metadata`,
      ),
      body,
      WriteResultSchema,
    ),
  patchDiagramAttributeMetadata: (id, classifierId, attributeId, body) =>
    patchJson(
      buildUrl(
        `/diagrams/${encodeIdentitySegment(id)}/entities/${encodeIdentitySegment(classifierId)}`
        + `/attributes/${encodeIdentitySegment(attributeId)}/metadata`,
      ),
      body,
      WriteResultSchema,
    ),
  previewDeleteDiagram: (id) =>
    deleteReq(buildUrl(`/diagrams/${encodeIdentitySegment(id)}`, { dry_run: true }), WriteResultSchema),
  deleteDiagram: (id) =>
    deleteNoContent(buildUrl(`/diagrams/${encodeIdentitySegment(id)}`, { dry_run: false })),
  ...viewpointMethods(),
  syncDiagramToModel: (id, body) =>
    postJson(
      buildUrl(`/diagrams/${encodeIdentitySegment(id)}/sync`), body, SyncDiagramToModelResultSchema,
    ),

  setEdgeLabel: (id, edgeKey, body) =>
    putJson(
      buildUrl(`/diagrams/${encodeIdentitySegment(id)}/edges/${encodeIdentitySegment(edgeKey)}/label`),
      body,
      WriteResultSchema,
    ),

  getMatrixConfig: (id: string) =>
    fetchJson(buildUrl(`/matrices/${encodeIdentitySegment(id)}/config`), MatrixConfigSchema),

  previewMatrix: (body: object) =>
    postJson(buildUrl('/matrices/preview'), body, MatrixPreviewResultSchema),

  createMatrixDiagram: (body: object) =>
    postJson(buildUrl('/matrices'), body, WriteResultSchema),

  editMatrixDiagram: (id: string, body: object) =>
    putJson(buildUrl(`/matrices/${encodeIdentitySegment(id)}`), body, WriteResultSchema),

  ...documentAndChangeMethods(),
  ...enterpriseAdminMethods(),

  planPromotion: (body) =>
    postJson(buildUrl('/promote/plan'), body, PromotionPlanSchema),

  executePromotion: (body) =>
    postJson(buildUrl('/promote/execute'), body, PromotionResultSchema),

  ...scratchpadMethods(),
  ...iconMethods(),
  ...diagramLayoutMethods(),
  ...diagramReadingMethods(),
  ...workspaceMethods(),
  ...stressAnalysisMethods(),
  ...candidatePictureMethods(),
})
