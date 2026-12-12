import type { DiagramStructure } from '../domain/schemas/diagramStructure'
import type { DiagramPartsPreview } from '../domain/schemas/diagramParts'
import type { ClassificationLevelsResponse } from '../domain/schemas/ontology'
import type { ChangeRepository } from './ChangeRepository'
import type { GitCredentialRepository } from './GitCredentialRepository'
import type { DocumentRepository } from './DocumentRepository'
import type { DiagramReadingRepository } from './DiagramReadingRepository'
import type { Effect } from 'effect'
import type { ListParams } from './ListParams'
import type {
  DiagramComposition, DiagramPartsPreviewBody, DiagramPatchBody, DiagramPreview, DiagramReplaceBody, DiagramWriteBody,
  EntityEditBody,
} from './diagramWriteBodies'
import type { EnterpriseAdminRepository } from './EnterpriseAdminRepository'
import type { IconRepository } from './IconRepository'
import type { DiagramLayoutRepository } from './DiagramLayoutRepository'
import type { CandidatePictureRepository } from './CandidatePictureRepository'
import type { ScratchpadRepository } from './ScratchpadRepository'
import type { StressAnalysisRepository } from './StressAnalysisRepository'
import type { RepoError } from './repositoryErrors'
import type { SyncChangesResult } from '../domain/schemas-changes'
import type {
  Stats,
  EntityList,
  RenderedEntityDetail,
  RenderedEntityContext,
  ConnectionList,
  Neighbors,
  SearchResult,
  ArtifactSearchResult,
  ReferenceSearchResult,
  DiagramList,
  DiagramDetail,
  DiagramTypeSummary,
  DiagramTypeUiConfig,
  DatatypeTypeCatalog,
  DatatypeTypeUsages,
  AllocatedIdentifier,
  DiagramContext,
  DiagramEntityDiscovery,
  WriteResult,
  ConnectionRemoval,
  SyncDiagramToModelResult,
  DiagramRefs,
  OntologyClassification,
  OntologyPair,
  EntitySchemaInfo,
  DiagramContextEntity,
  EntityDisplayInfo,
  EntityDisplaySearchResult,
  DiagramPreviewResult,
  DiagramConnection,
  MatrixConfig,
  MatrixPreviewResult,
  PromotionPlan,
  PromotionResult,
  RelationChoice,
  SyncStatus,
  SyncSaveResult,
  EnterpriseWithdrawal,
  ServerInfo,
  ModuleSummary,
  WriteHelp,
  GroupList,
  GroupAxis,
  EntityTaxonomy,
  AuthoringGuidance,
  DiagramViewpointProjection,
  ViewpointProjection,
  ViewpointDefinitionEnvelope,
  CriteriaCatalog,
  ViewpointPersistResult,
  ViewpointPins,
  ViewpointReferencer,
  ViewpointExecutionRequest,
  ViewpointExecutionResult,
  ViewpointDiagramResult,
} from '../domain'
import type { NotFoundError } from '../domain'
import type { MarkdownError } from '../application/MarkdownService'

export type Direction = 'any' | 'outbound' | 'inbound'

export type RepoScope = 'engagement' | 'global'

export type { DiagramComposition, DiagramWriteBody, ListParams, RepoError }

/** Outbound port: the application's view of the model backend. */
export interface ModelRepository
  extends EnterpriseAdminRepository, ScratchpadRepository, IconRepository, DiagramReadingRepository,
    DiagramLayoutRepository, GitCredentialRepository,
    ChangeRepository, DocumentRepository, StressAnalysisRepository, CandidatePictureRepository {
  readonly getServerInfo: () => Effect.Effect<ServerInfo, RepoError>
  readonly listModules: () => Effect.Effect<readonly ModuleSummary[], RepoError>
  readonly getStats: () => Effect.Effect<Stats, RepoError>
  readonly listEntities: (params?: ListParams) => Effect.Effect<EntityList, RepoError>
  /** Every entity the filters select, all pages walked: for a view that shows the whole population. */
  readonly listEveryEntity: (params?: ListParams) => Effect.Effect<EntityList, RepoError>
  readonly listEntityTaxonomy: (params?: ListParams) => Effect.Effect<EntityTaxonomy, RepoError>
  readonly getEntity: (id: string) => Effect.Effect<RenderedEntityDetail, RepoError | NotFoundError | MarkdownError>
  readonly getEntityContext: (
    id: string,
  ) => Effect.Effect<RenderedEntityContext, RepoError | NotFoundError | MarkdownError>
  readonly getConnections: (
    entityId: string, direction?: Direction, connType?: string,
  ) => Effect.Effect<ConnectionList, RepoError>
  /**
   * The connections among a set of entities — every model edge with both ends in the set.
   *
   * Distinct from asking each entity for its own connections and merging: an edge between two
   * members is incident to neither of the entities a caller happened to name, so no star query
   * ever returns it, and the drawn edge set ends up depending on which node was clicked first.
   */
  readonly getConnectionsAmong: (entityIds: readonly string[]) => Effect.Effect<ConnectionList, RepoError>
  /** How the governing meta-ontology classifies elements and relationships, as data. */
  readonly getClassificationLevels: () => Effect.Effect<ClassificationLevelsResponse, RepoError>
  readonly getNeighbors: (
    entityId: string, maxHops?: number,
  ) => Effect.Effect<Neighbors, RepoError>
  readonly search: (
    query: string, limit?: number,
  ) => Effect.Effect<SearchResult, RepoError>
  readonly listDiagrams: (params?: {
    diagram_type?: string; status?: string; group?: string; scope?: string; stakeholder?: string;
  }) => Effect.Effect<DiagramList, RepoError>
  readonly listDiagramTypes: () => Effect.Effect<DiagramTypeSummary[], RepoError>
  readonly getDiagramTypeUiConfig: (type: string) => Effect.Effect<DiagramTypeUiConfig, RepoError | NotFoundError>
  /** Every rule the type declares about a diagram's own content: what the canvas evaluates its offers from. */
  readonly getDiagramTypeStructure: (type: string) => Effect.Effect<DiagramStructure, RepoError | NotFoundError>
  readonly getDatatypeTypes: (params?: {
    query?: string; scope?: string; kind?: string; limit?: number;
    cursor?: string; diagramId?: string;
  }) => Effect.Effect<DatatypeTypeCatalog, RepoError>
  readonly getDatatypeTypeUsages: (typeId: string) => Effect.Effect<DatatypeTypeUsages, RepoError>
  /** `diagram_type` + `entity_type` are a composite key: the type must be one that diagram type owns. */
  readonly allocateDiagramEntityId: (body: {
    diagram_type: string; entity_type: string; name_hint?: string; scope?: 'diagram' | 'model';
  }) => Effect.Effect<AllocatedIdentifier, RepoError>
  readonly getDiagram: (id: string) => Effect.Effect<DiagramDetail, RepoError | NotFoundError>
  readonly getDiagramContext: (id: string) => Effect.Effect<DiagramContext, RepoError | NotFoundError>
  readonly diagramImageUrl: (filename: string) => string
  readonly getDiagramRefs: (
    sourceId: string, targetId: string,
  ) => Effect.Effect<DiagramRefs, RepoError>
  readonly addConnection: (body: {
    source_entity: string; connection_type: string; target_entity: string;
    description?: string; src_multiplicity?: string; tgt_multiplicity?: string;
    /** A concept may carry several (ArchiMate §15.2), so the wire field is the list the
     *  server declares — `specialization` was refused outright by a body that forbids extras. */
    specializations?: readonly string[];
    /** Attributes declared by the pair's effective metadata schema. */
    metadata?: Record<string, unknown>;
    dry_run?: boolean;
  }) => Effect.Effect<WriteResult, RepoError>
  /** Identity is the composite id; the body carries only what changes. */
  readonly editConnection: (connectionId: string, body: {
    description?: string; src_multiplicity?: string; tgt_multiplicity?: string;
    /** Omitted leaves what the connection has; `[]` clears it. A single-select cannot express a
     *  connection carrying several, so it is sent only when the reader actually changed it. */
    specializations?: readonly string[];
    /** Replaces the schema-declared attributes wholesale; {} clears them. */
    metadata?: Record<string, unknown>;
    dry_run?: boolean;
  }) => Effect.Effect<WriteResult, RepoError>
  /** The deletion as a dry run: what it writes nothing of, and the diagrams it would take the relation out of. */
  readonly previewRemoveConnection: (connectionId: string) => Effect.Effect<ConnectionRemoval, RepoError>
  readonly removeConnection: (connectionId: string) => Effect.Effect<void, RepoError>
  /** A delta over a set-valued relation: what to add and remove, not what the set becomes. */
  readonly manageConnectionAssociations: (connectionId: string, body: {
    add_entities?: string[]; remove_entities?: string[];
    dry_run?: boolean;
  }) => Effect.Effect<WriteResult, RepoError>
  readonly getWriteHelp: () => Effect.Effect<WriteHelp, RepoError>
  readonly getOntologyClassification: (sourceType: string) => Effect.Effect<OntologyClassification, RepoError>
  readonly getOntologyPair: (sourceType: string, targetType: string) => Effect.Effect<OntologyPair, RepoError>
  readonly getAuthoringGuidance: (params: {
    entityTypes?: string[]; domains?: string[]; diagramType?: string; target?: string;
  }) => Effect.Effect<AuthoringGuidance, RepoError>
  readonly createEntity: (body: {
    artifact_type: string; name: string; summary?: string;
    /** The model-project collection this artifact is filed in — its home. */
    group?: string;
    properties?: Record<string, string>; attribute_types?: Record<string, string>;
    notes?: string; keywords?: string[]; specializations?: string[];
    version?: string; status?: string;
    dry_run?: boolean;
  }) => Effect.Effect<WriteResult, RepoError>
  readonly editEntity: (id: string, body: EntityEditBody) => Effect.Effect<WriteResult, RepoError>
  /**
   * What deleting this entity would do. Two names rather than one with a flag: the two are
   * different exchanges — a plan has a body, a committed deletion answers 204 and has none — and a
   * boolean whose value changes the return type is a signature that cannot be read.
   */
  readonly previewDeleteEntity: (id: string) => Effect.Effect<WriteResult, RepoError>
  readonly deleteEntity: (id: string) => Effect.Effect<void, RepoError>
  readonly getEntitySchemata: (artifactType: string, specialization?: string) => Effect.Effect<EntitySchemaInfo, RepoError>
  readonly getDiagramEntities: (diagramId: string) => Effect.Effect<DiagramContextEntity[], RepoError>
  readonly getDiagramConnections: (diagramId: string) => Effect.Effect<DiagramConnection[], RepoError>
  readonly getEntityDisplayItem: (artifactId: string) => Effect.Effect<EntityDisplayInfo, RepoError>
  readonly searchEntityDisplay: (params: {
    query: string
    limit?: number
    diagramType?: string
    domains?: string[]
    entityTypes?: string[]
    /** Exact keyword facet — every listed keyword must be on the entity. */
    keywords?: string[]
    cursor?: string
    /** Narrow the accepted entity types by this viewpoint's scope, intersected with diagramType's. */
    viewpoint?: string
  }) => Effect.Effect<EntityDisplaySearchResult, RepoError>
  readonly discoverDiagramEntities: (params: {
    includedEntityIds?: string[]
    query?: string
    diagramType?: string
    maxHops?: number
    limit?: number
    viewpoint?: string
  }) => Effect.Effect<DiagramEntityDiscovery, RepoError>
  /** The same composition the writes take, so the preview is of the diagram they would make. */
  /** The stored diagram drawn with a canvas session's part commands applied, as Save applies them; writes nothing. */
  readonly previewDiagramParts: (id: string, body: DiagramPartsPreviewBody) =>
    Effect.Effect<DiagramPartsPreview, RepoError>
  readonly previewDiagram: (body: DiagramPreview) =>
    Effect.Effect<DiagramPreviewResult, RepoError>
  readonly createDiagram: (body: DiagramWriteBody & { keywords?: string[] }) =>
    Effect.Effect<WriteResult, RepoError>
  /** Whole-diagram replacement, so PUT: the body states what the diagram becomes, not a delta. */
  readonly editDiagram: (id: string, body: DiagramReplaceBody) =>
    Effect.Effect<WriteResult, RepoError>
  /** A delta over the stored diagram, so PATCH: the body names what changes, and the rest stays as stored. */
  readonly patchDiagram: (id: string, body: DiagramPatchBody) =>
    Effect.Effect<WriteResult, RepoError>
  /**
   * Merge a whitelisted metadata delta into one datatype classifier. The server reads the file and
   * merges — the GUI sends only the target ids and the delta, never the whole diagram-entities map.
   *
   * Two methods rather than one with an optional `attribute_id`, because they address two different
   * resources and the server says so: `/…/entities/{clf}/metadata` and
   * `/…/entities/{clf}/attributes/{a}/metadata`, two operation ids, and a body that **forbids**
   * `attribute_id` outright. This port used to carry one method with that field in the body, which is
   * the shape the backend's redesign removed and which the client never followed: every attribute
   * metadata edit from the diagram sidebar answered 422, because the field the client sent to select
   * the resource is the field the server rejects. Nothing caught it because nothing had ever driven
   * the method — it was one of 42 in the conformance harness's unexercised register.
   */
  readonly patchDiagramClassifierMetadata: (id: string, classifierId: string, body: {
    patch: Record<string, unknown>; dry_run?: boolean;
  }) => Effect.Effect<WriteResult, RepoError>
  /** The same, one level deeper: the attribute is identity, not a body field. */
  readonly patchDiagramAttributeMetadata: (
    id: string, classifierId: string, attributeId: string, body: {
      patch: Record<string, unknown>; dry_run?: boolean;
    },
  ) => Effect.Effect<WriteResult, RepoError>
  readonly getViewpointProjection: (diagramId: string) => Effect.Effect<DiagramViewpointProjection, RepoError>
  readonly listViewpointDefinitions: () => Effect.Effect<readonly ViewpointDefinitionEnvelope[], RepoError>
  /** Fixed, unstyled content — repository-context execution by slug or ad-hoc query. */
  readonly executeViewpoint: (request: ViewpointExecutionRequest) => Effect.Effect<ViewpointExecutionResult, RepoError>
  /** GUI-only styled sibling of `executeViewpoint` — never exposed to MCP. */
  readonly executeViewpointProjection: (
    request: ViewpointExecutionRequest,
  ) => Effect.Effect<ViewpointProjection, RepoError>
  /** GUI-only ad-hoc ArchiMate-notation rendering behind the `diagram` execution
   * representation — never exposed to MCP, never persisted. */
  readonly executeViewpointDiagram: (
    request: ViewpointExecutionRequest,
  ) => Effect.Effect<ViewpointDiagramResult, RepoError>
  readonly getCriteriaCatalog: () => Effect.Effect<CriteriaCatalog, RepoError>
  readonly summarizeViewpointQuery: (query: unknown) => Effect.Effect<string, RepoError>
  readonly exportViewpointCsv: (body: {
    slug?: string; query?: unknown; parameters?: Record<string, unknown>; presentation?: unknown
  }) => Effect.Effect<string, RepoError>
  readonly createViewpointDefinition: (body: {
    definition: Record<string, unknown>; dry_run?: boolean; fork_of?: string
  }) => Effect.Effect<ViewpointPersistResult, RepoError>
  /** The slug comes from the path; the body carries the definition, whose own slug must agree. */
  readonly replaceViewpointDefinition: (slug: string, body: {
    definition: Record<string, unknown>; dry_run?: boolean
  }) => Effect.Effect<ViewpointPersistResult, RepoError>
  /** What deleting would do, and what stands in its way. Deletes nothing. */
  readonly previewDeleteViewpointDefinition: (
    slug: string,
  ) => Effect.Effect<ViewpointPersistResult, RepoError>
  /** Deletes, and reports nothing — a refusal arrives as a typed error, not as `ok: false`. */
  readonly deleteViewpointDefinition: (slug: string) => Effect.Effect<void, RepoError>
  readonly getViewpointReferencers: (slug: string) => Effect.Effect<readonly ViewpointReferencer[], RepoError>
  readonly getViewpointPins: () => Effect.Effect<ViewpointPins, RepoError>
  readonly setViewpointPins: (slugs: readonly string[]) => Effect.Effect<ViewpointPins, RepoError>
  readonly previewDeleteDiagram: (id: string) => Effect.Effect<WriteResult, RepoError>
  readonly deleteDiagram: (id: string) => Effect.Effect<void, RepoError>
  readonly syncDiagramToModel: (id: string, body: {
    dry_run?: boolean;
  }) => Effect.Effect<SyncDiagramToModelResult, RepoError>
  readonly setEdgeLabel: (id: string, edgeKey: string, body: {
    label: string | null; dry_run?: boolean;
  }) => Effect.Effect<WriteResult, RepoError>
  // Admin writes live in `EnterpriseAdminRepository`; this port extends it, so a caller still
  // sees one surface while the enterprise tier keeps its own file.
  readonly planPromotion: (body: {
    entity_id?: string;
    entity_ids?: string[];
    exclude_entity_ids?: string[];
    document_ids?: string[];
    diagram_ids?: string[];
    relation_outcomes?: Record<string, RelationChoice>;
  }) => Effect.Effect<PromotionPlan, RepoError>
  readonly executePromotion: (body: {
    entity_id?: string;
    entity_ids?: string[];
    exclude_entity_ids?: string[];
    document_ids?: string[];
    diagram_ids?: string[];
    conflict_resolutions?: Array<{
      engagement_id: string;
      strategy: 'accept_engagement' | 'accept_enterprise' | 'merge';
      merged_fields?: Record<string, unknown>;
    }>;
    group_mapping_resolutions?: Record<string, string>;
    relation_outcomes?: Record<string, RelationChoice>;
    /** The digest of the plan read: an execution whose own plan differs is refused, naming what changed. */
    plan_digest?: string;
    dry_run?: boolean;
  }) => Effect.Effect<PromotionResult, RepoError>
  // ── Sync / save workflow ──────────────────────────────────────────────────
  readonly getSyncStatus: () => Effect.Effect<SyncStatus, RepoError>
  readonly saveEngagementChanges: (body: { message: string; push?: boolean }) => Effect.Effect<SyncSaveResult, RepoError>
  readonly saveEnterpriseChanges: (body: { message: string }) => Effect.Effect<SyncSaveResult, RepoError>
  readonly submitEnterpriseChanges: () => Effect.Effect<SyncSaveResult, RepoError>
  /** Discard the enterprise working branch, taking back the promotions among its changes. */
  readonly withdrawEnterpriseChanges: () => Effect.Effect<EnterpriseWithdrawal, RepoError>
  /** The promotions withdrawing would take back; nothing is done. */
  readonly previewEnterpriseWithdrawal: () => Effect.Effect<EnterpriseWithdrawal, RepoError>
  readonly getChanges: (repo: 'engagement' | 'enterprise') => Effect.Effect<SyncChangesResult, RepoError>
  readonly artifactSearch: (q: string, params?: {
    limit?: number; include_documents?: boolean; include_diagrams?: boolean;
  }) => Effect.Effect<ArtifactSearchResult, RepoError>
  readonly searchReferenceArtifacts: (params: {
    q?: string
    kind?: 'entity' | 'diagram' | 'document'
    domains?: string[]
    entity_types?: string[]
    doc_types?: string[]
    limit?: number
  }) => Effect.Effect<ReferenceSearchResult, RepoError>
  readonly getMatrixConfig: (id: string) => Effect.Effect<MatrixConfig, RepoError>
  readonly previewMatrix: (body: object) => Effect.Effect<MatrixPreviewResult, RepoError>
  readonly createMatrixDiagram: (body: object) => Effect.Effect<WriteResult, RepoError>
  readonly editMatrixDiagram: (id: string, body: object) => Effect.Effect<WriteResult, RepoError>
  // ── Group lifecycle ───────────────────────────────────────────────────────────
  readonly listGroups: (kind?: GroupAxis) => Effect.Effect<GroupList, RepoError>
  readonly createGroup: (body: { kind: string; slug: string; name: string; description?: string; order?: number; meta_ontology?: string; type_filter?: string[] }) => Effect.Effect<Record<string, unknown>, RepoError>
  // A group is named by the pair (axis kind, slug), and both are path parameters — so both are
  // arguments here rather than fields of a body that would say the same thing twice.
  readonly renameGroup: (kind: string, slug: string, body: { name?: string; new_slug?: string }) => Effect.Effect<Record<string, unknown>, RepoError>
  readonly archiveGroup: (kind: string, slug: string, body: { confirm?: string }) => Effect.Effect<Record<string, unknown>, RepoError>
  readonly unarchiveGroup: (kind: string, slug: string) => Effect.Effect<Record<string, unknown>, RepoError>
  readonly deleteGroup: (kind: string, slug: string, confirm?: string) => Effect.Effect<Record<string, unknown>, RepoError>
  readonly updateGroup: (kind: string, slug: string, body: { name?: string; description?: string; meta_ontology?: string; type_filter?: string[] | null }) => Effect.Effect<Record<string, unknown>, RepoError>

}
