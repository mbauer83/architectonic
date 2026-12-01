import { describe, expect, it } from 'vitest'
import { buildReferenceMarkdown, draftDocumentPath, relativePathBetweenArtifacts } from './referenceLinks.js'

describe('repository-relative artifact links', () => {
  it('keeps the project prefix when linking from a document to a model entity', () => {
    expect(buildReferenceMarkdown({
      currentPath: 'docs/adr/review/decision.md',
      targetPath: 'projects/platform/model/motivation/requirement/requirement.md',
      title: 'Requirement',
      section: 'Design constraints',
    })).toBe('[Requirement - Design constraints](../../../projects/platform/model/motivation/requirement/requirement.md#design-constraints)')
  })

  it('uses the selected document collection as the link origin for a draft', () => {
    const draft = draftDocumentPath('adr', 'decisions', 'platform')
    expect(relativePathBetweenArtifacts(draft, 'docs/decisions/security/threats.md'))
      .toBe('../security/threats.md')
  })
})
