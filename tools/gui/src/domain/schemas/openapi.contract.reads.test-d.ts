import { describe, expectTypeOf, it } from 'vitest'
import type { Immutable, SchemaType } from './contractOracle'
import type { components } from './openapi.generated'
import type {
  DerivedNeighborhoodSchema,
  DirectNeighborhoodSchema,
  DocumentReferenceSchema,
  ScratchpadReferenceSchema,
  EntityAdviceSchema,
  EntityContextSchema,
  EntityDetailSchema,
  EntityListSchema,
  EntitySummarySchema,
} from './entities'
import type {
  ChangeDiscardedSchema,
  ChangeListSchema,
  ChangeRebasedSchema,
  ChangeSubmittedSchema,
  ChangeSummarySchema,
  FieldDivergenceSchema,
  RebasedChangeSchema,
} from './changes'
import type { DocumentDetailSchema, DocumentListSchema } from './documents'
import type { DiagramListSchema, DiagramSummarySchema } from './diagram-types'
import type { DiagramStructureSchema } from './diagramStructure'
import type { DiagramPartsPreviewSchema } from './diagramParts'
import type {
  ConnectionListResponseSchema,
  ConnectionListSchema,
  ConnectionRecordSchema,
} from './connections'
import type {
  ClassificationLevelResponseSchema,
  ClassificationLevelsResponseSchema,
} from './ontology'

/**
 * The four busiest reads in the application, held against the published document.
 *
 * These were the largest unasserted shapes in the contract: the entity list and detail, the document
 * detail, the diagram list and the connection list — every one of them on a screen the user opens
 * first. Each carried drift the checked shapes did not:
 *
 * - the entity row declared seven fields no route sends, one of which (`display_alias`) belongs to a
 *   *diagram* read and was the only one anything read;
 * - the entity detail declared `content_html`, which the client renders and no response carries, and
 *   omitted `attributes` while reading `properties` in its place;
 * - the document detail declared `content_text`, `extra` and `is_global` optional against a route
 *   that reads in `full` mode unconditionally, and omitted `group` and `last_updated` entirely;
 * - the connection row declared six always-sent fields optional and omitted `gar_artifact_id`, the
 *   one field that distinguishes a global-artifact proxy from its referent.
 *
 * Two of the mismatches were the *server's*: `record_type` and a document's `artifact_type` were
 * published as `str` where the producer writes a constant, and `display_blocks` as a map of `Any`
 * where `EntityRecord` holds a map of `str`. Those were tightened rather than loosened here — the
 * document owns the contract, so an imprecise declaration is fixed at its source.
 */

describe('the entity list', () => {
  it('decodes the page envelope and the row inside it', () => {
    expectTypeOf<SchemaType<typeof EntityListSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['EntityListResponse']>
    >()
    expectTypeOf<SchemaType<typeof EntitySummarySchema>>().toEqualTypeOf<
      Immutable<components['schemas']['EntitySummary']>
    >()
  })
})

describe('the entity detail', () => {
  it('decodes the record, its parsed sections and its degree', () => {
    expectTypeOf<SchemaType<typeof EntityDetailSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['EntityDetailResponse']>
    >()
  })

  it('decodes the advice: one line per kind, and a derived relationship as data', () => {
    expectTypeOf<SchemaType<typeof EntityAdviceSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['EntityAdvice']>
    >()
  })

  it('decodes each scratchpad whose notes point at the entity', () => {
    expectTypeOf<SchemaType<typeof ScratchpadReferenceSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['ScratchpadReference']>
    >()
  })

  it('decodes each document that cites the entity', () => {
    expectTypeOf<SchemaType<typeof DocumentReferenceSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['DocumentReference']>
    >()
  })

})

describe('the document detail', () => {
  it('decodes one document with its content', () => {
    expectTypeOf<SchemaType<typeof DocumentDetailSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['DocumentDetailResponse']>
    >()
  })
})

describe('the diagram list', () => {
  it('decodes the page envelope and the row inside it', () => {
    expectTypeOf<SchemaType<typeof DiagramListSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['DiagramListResponse']>
    >()
    expectTypeOf<SchemaType<typeof DiagramSummarySchema>>().toEqualTypeOf<
      Immutable<components['schemas']['DiagramSummary']>
    >()
  })
})

describe('the classification levels', () => {
  it('decodes the payload and one level, with the id an opaque string', () => {
    // Both, because the graph filter reads the levels *and* each level's fields. The assertion is
    // what keeps `id` and `source` opaque: a generated union over this meta-ontology's ids would
    // typecheck here today and fail to compile the moment a second one declared its own chain.
    expectTypeOf<SchemaType<typeof ClassificationLevelsResponseSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['ClassificationLevelsResponse']>
    >()
    expectTypeOf<SchemaType<typeof ClassificationLevelResponseSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['ClassificationLevelResponse']>
    >()
  })
})

describe('the connection list', () => {
  it('decodes the envelope, the list it wraps and one row', () => {
    // All three, because the adapter unwraps the envelope and hands callers the list: an assertion
    // on the envelope alone would leave the type the *port* speaks in unchecked.
    expectTypeOf<SchemaType<typeof ConnectionListResponseSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['ConnectionListResponse']>
    >()
    expectTypeOf<SchemaType<typeof ConnectionListSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['ConnectionSummary'][]>
    >()
    expectTypeOf<SchemaType<typeof ConnectionRecordSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['ConnectionSummary']>
    >()
  })
})

describe('the entity context', () => {
  /**
   * `connections` was `dict[str, list[ContextConnection]]` on the DTO, so the document published "an
   * object with arbitrary string keys" for a set of exactly three — and the decoder, which names all
   * three and no others, could not be compared to it at all. The grouping is decided in the
   * application read model, so that is where it is closed; `ConnectionDirection` is named there too,
   * having previously been a `Literal` in the delivery layer and a bare `str` in the layer that
   * produces it.
   *
   * `etag` and `generation` carried `| None = None`, publishing as optional two fields the read model
   * types as required — on a route with `response_model_exclude_none=True`, so a None would have been
   * dropped from the body whose whole purpose is to say which snapshot it came from.
   */
  it('decodes an entity with its connections grouped by direction', () => {
    expectTypeOf<SchemaType<typeof EntityContextSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['EntityContextResponse']>
    >()
  })
})

describe('the neighbourhood', () => {
  it('decodes a direct neighbourhood, and the hop map inside it', () => {
    expectTypeOf<SchemaType<typeof DirectNeighborhoodSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['DirectNeighborhood']>
    >()
  })

  it('decodes a derived neighbourhood, each row saying which way it runs', () => {
    expectTypeOf<SchemaType<typeof DerivedNeighborhoodSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['DerivedNeighborhood']>
    >()
  })
})

describe('the document list', () => {
  // `DocumentSummary.group` was `optional` on the client and required with no default on the DTO, so
  // the route would answer 500 rather than omit it. The client was the permissive side.
  it('decodes a page of documents, and one row', () => {
    expectTypeOf<SchemaType<typeof DocumentListSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['DocumentListResponse']>
    >()
  })
})

describe('the local changes this repository holds', () => {
  // A change row names the artifact by name and by the local reference standing for it. The
  // enterprise id is what the change is against, and is never the only identifier offered — a client
  // cannot open it.
  it('decodes the list, one row, and what a discard did', () => {
    expectTypeOf<SchemaType<typeof ChangeListSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['ChangeListResponse']>
    >()
    expectTypeOf<SchemaType<typeof ChangeSummarySchema>>().toEqualTypeOf<
      Immutable<components['schemas']['ChangeSummary']>
    >()
    expectTypeOf<SchemaType<typeof ChangeDiscardedSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['ChangeDiscardedResponse']>
    >()
    expectTypeOf<SchemaType<typeof FieldDivergenceSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['FieldDivergence']>
    >()
    expectTypeOf<SchemaType<typeof ChangeRebasedSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['ChangeRebasedResponse']>
    >()
    expectTypeOf<SchemaType<typeof RebasedChangeSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['RebasedChange']>
    >()
    expectTypeOf<SchemaType<typeof ChangeSubmittedSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['ChangeSubmittedResponse']>
    >()
  })
})

describe('a canvas session previewed', () => {
  it('decodes the content, picture, findings and refusal of a parts preview', () => {
    expectTypeOf<SchemaType<typeof DiagramPartsPreviewSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['DiagramPartsPreviewResponse']>
    >()
  })
})

describe('diagram type structure', () => {
  it('decodes every facet, arrangement and deletion rule a type declares', () => {
    expectTypeOf<SchemaType<typeof DiagramStructureSchema>>().toEqualTypeOf<
      Immutable<components['schemas']['DiagramStructureResponse']>
    >()
  })
})
