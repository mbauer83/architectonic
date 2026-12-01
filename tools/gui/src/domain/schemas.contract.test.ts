import { describe, expect, it } from 'vitest'
import { Schema } from 'effect'
import {
  AssuranceNodeListSchema,
  DiagramContextSchema,
  SearchResultSchema,
} from './schemas'
import { C4NavigationSchema } from './schemas/diagrams'

// Reduced, representative responses captured from the running backend on 2026-06-21.
// Fields are preserved verbatim; large arrays and source bodies are reduced to one item.
//
// The assurance node was recaptured when the record gained one shape across the four backends: it no
// longer carries `created_by` — a SQLCipher column with an empty default that nothing writes and
// nothing reads — and it now carries `failure_type` and `mode`, which every store had always written.
const SEARCH_RESPONSE = {
  query: 'document',
  next_cursor: null,
  total: 1,
  items: [{
    score: 1.0030534374868902,
    record_type: 'document',
    baseline_standing: { kind: 'enterprise-baseline' as const },
    artifact_id: 'ADR@1780761609.GQWvwi.markdown-file-based-architecture-repository',
    name: 'Markdown File-Based Architecture Repository',
    status: 'accepted',
    // Sent on every hit. The decoder declared it nowhere, so this capture had dropped it too — the
    // one direction of drift a decoder cannot report on its own.
    last_updated: '2026-07-07',
    artifact_type: 'adr',
  }],
}

const ASSURANCE_NODES_RESPONSE = {
  items: [{
    node_id: 'LSS@1781181599.wczn.d5fa5c',
    node_type: 'loss',
    name: 'Disclosure of confidential assurance evidence to unauthorized parties',
    status: 'draft',
    tlp: 'TLP:AMBER',
    concern_class: 'security',
    disposition: null,
    uca_type: null,
    // Written by every store and absent from this capture until the record was projected at the
    // store boundary — the decoder did not declare them either, so a failure mode's own
    // discriminators were invisible to a client that had decoded it successfully.
    failure_type: null,
    mode: null,
    binding_status: null,
    node_role: null,
    attributes_json: '{}',
    content_text: 'Assurance evidence is disclosed to an unauthorized party.',
    created_at: '2026-06-11T12:39:59Z',
    updated_at: '2026-06-11T12:39:59Z',
    analysis_id: null,
    // The engagement the node was made in; null on one made before nodes recorded it.
    engagement: null,
    // Degrees over the exposure-filtered edge set, which is why they belong to the response rather
    // than to the stored record.
    conn_in: 0,
    conn_out: 1,
  }],
  next_cursor: null,
  total: 1,
  visibility_limited: true,
}

const C4_CONTEXT_RESPONSE = {
  diagram: {
    artifact_id: 'CC@1780829785.Z_fI-N.amp-containers',
    artifact_type: 'diagram',
    name: 'AMP — Containers',
    diagram_type: 'c4-container',
    version: '0.1.0',
    status: 'draft',
    record_type: 'diagram',
    baseline_standing: { kind: 'enterprise-baseline' as const },
    path: '/diagram-catalog/diagrams/amp-containers.puml',
    is_global: false,
    content_snippet: '',
    puml_source: '@startuml\n@enduml\n',
    // The revision a replacement sends back (`base_revision`), which every diagram read answers since 0.12.0.
    revision: '0f1e2d3c4b5a6978-0f1e2d3c4b5a6978-0f1e2d3c4b5a6978',
  },
  entities: [{
    artifact_id: 'ROL@1776633082.udXPfB.ai-agent',
    artifact_type: 'role',
    name: 'AI Agent',
    version: '0.1.0',
    status: 'draft',
    domain: 'common',
    subdomain: 'role',
    path: '/model/common/role/ai-agent.md',
    is_global: false,
    baseline_standing: { kind: 'enterprise-baseline' as const },
    group: 'uncategorized',
    display_alias: 'ROL_udXPfB',
    // The context read added what the element's box says and what the body calls each instance
    // (0.9.1); the capture carries both as the current backend serves them.
    element_label: 'AI Agent',
    specializations: [],
  }],
  connections: [],
  drawn_labels: { 'ROL@1776633082.udXPfB.ai-agent': 'AI Agent' },
  candidate_connections: [],
  suggested_entities: [],
  explicit_connection_pairs: [['ROL_udXPfB', 'APP_Ne0utf']],
  generation: 12,
  etag: 'W/"model-12-91e6f958e17e7b4b4901"',
  // The C4 kind's own region of the read. Merged into the envelope until 0.2.0, which made the
  // whole response an open object; namespaced now, so the envelope closes.
  type_extras: {
    c4_navigation: {
      current_level: 2,
      scope_entity_id: 'APP@1780783671.hkrdtm.architecture-management-platform',
      scope_entity_ids: ['APP@1780783671.hkrdtm.architecture-management-platform'],
      scope_entity_name: 'Architecture Management Platform',
      scope_entity_names: ['Architecture Management Platform'],
      parent_diagrams: [{
        diagram_id: 'CSC@1780829783.z8RRON.amp-system-context',
        diagram_name: 'AMP — System Context',
        diagram_type: 'c4-system-context',
      }],
      child_diagrams: [],
      deployment_diagrams: [{
        diagram_id: 'CDP@1780829784.a1B2c3.amp-deployment',
        diagram_name: 'AMP — Deployment',
        diagram_type: 'c4-deployment',
      }],
      subject_diagrams: [],
    },
  },
}

describe('captured backend response contracts', () => {
  it('decodes a search response containing a document hit', () => {
    expect(Schema.decodeUnknownSync(SearchResultSchema)(SEARCH_RESPONSE).items[0].record_type)
      .toBe('document')
  })

  it('decodes a confidential assurance-node response', () => {
    expect(Schema.decodeUnknownSync(AssuranceNodeListSchema)(ASSURANCE_NODES_RESPONSE).items[0].tlp)
      .toBe('TLP:AMBER')
  })

  it('decodes a model-backed C4 diagram context', () => {
    // `type_extras` is the diagram kind's own region, so the envelope decodes it as unknown and a
    // consumer that knows the kind decodes the part it came for. Done here with the schema rather
    // than the view's reader: a domain test must not reach into `ui/`.
    const decoded = Schema.decodeUnknownSync(DiagramContextSchema)(C4_CONTEXT_RESPONSE)
    const nav = Schema.decodeUnknownSync(C4NavigationSchema)(decoded.type_extras?.c4_navigation)
    expect(nav.current_level).toBe(2)
  })

  it('rejects wire drift in a required field', () => {
    const drifted = { ...ASSURANCE_NODES_RESPONSE, total: '1' }
    expect(() => Schema.decodeUnknownSync(AssuranceNodeListSchema)(drifted)).toThrow()
  })
})
