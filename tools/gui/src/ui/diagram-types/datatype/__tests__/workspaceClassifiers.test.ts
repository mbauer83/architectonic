/**
 * DT-6: a card named as a classifier the workspace has is warned of under the name (W333), never refused — a name on
 * this diagram read from the session's content, one elsewhere from the type's catalogue, followed past its first page.
 */
import { describe, expect, it } from 'vitest'
import { Effect } from 'effect'
import type { DatatypeTypeCatalog } from '../../../../domain/schemas/diagram-types'
import { datatypeNaming } from '../datatypeSheet'
import { nameClash, readWorkspaceClassifiers } from '../workspaceClassifiers'
import { diagram, session } from './datatypeSession'

const classifier = (label: string, host: string) => ({ type_id: label, label, kind: 'class', scope: 'engagement',
  host_diagram_id: host })
const pages: Readonly<Record<string, DatatypeTypeCatalog>> = {
  first: { generation: 1, primitives: [], next_cursor: 'second',
    classifiers: [classifier('Entity', 'DATATY@2.other'), classifier('Artifact', 'DATATY@1.here')] },
  second: { generation: 1, primitives: [], next_cursor: null, classifiers: [classifier('Document', 'DATATY@3.more')] },
}
const service = {
  getDatatypeTypes: (params?: { cursor?: string }) => Effect.succeed(pages[params?.cursor ?? 'first']),
}

describe('naming a card as a classifier the workspace has (DT-6, W333)', () => {
  it('warns of a name elsewhere in the workspace, on any page, a name on this diagram, and a primitive', async () => {
    await readWorkspaceClassifiers(service, 'DATATY@1.here')
    const content = diagram()

    expect(nameClash(content, ['String'], 'dia', ' entity ')).toBe('A classifier named Entity exists in this workspace '
      + '(W333)')
    expect(nameClash(content, ['String'], 'dia', 'Document')).toContain('Document exists in this workspace')
    expect(nameClash(content, ['String'], 'dia', 'artifact')).toBe('A classifier named Artifact is already on this '
      + 'diagram (W333)')
    expect(nameClash(content, ['String'], 'art', 'Artifact')).toBeNull()
    expect(nameClash(content, ['String'], 'dia', 'String')).toBe('String is a built-in primitive type (W333)')
    expect(nameClash(content, ['String'], 'dia', 'Revision')).toBeNull()
  })

  it('is what naming a card in place says under its field', async () => {
    await readWorkspaceClassifiers(service, 'DATATY@1.here')

    expect(datatypeNaming('dia', session(diagram()))?.warn?.('Entity')).toContain('exists in this workspace')
    expect(datatypeNaming('pk', session(diagram()))?.warn).toBeUndefined()
  })
})
