import { describe, expect, it } from 'vitest'
import { representedBy } from '../canvasNewDiagram'
import { elementMenuItems } from '../canvasElementMenu'
import { DIAGRAM_WORDS } from '../canvasWords'

const CONTENT = {
  nodes: [
    { id: 'a', kind: 'lifeline', fields: { entity_id: 'APP@1.a' } },
    { id: 'b', kind: 'lifeline', fields: { entity_id: 'APP@1.a' } },
    { id: 'c', kind: 'lifeline', fields: { entity_id: '' } },
    { id: 'd', kind: 'lifeline', fields: { entity_id: 'APP@2.d' } },
  ],
  links: [],
}

describe('a new diagram from a canvas', () => {
  it('starts with the elements the selected parts stand for, each once', () => {
    expect(representedBy(CONTENT, ['a', 'b', 'c'])).toEqual(['APP@1.a'])
    expect(representedBy(CONTENT, [])).toEqual([])
  })

  it('is in an element\'s menu only where the host shows the form', () => {
    const ids = (offered: boolean) => elementMenuItems(DIAGRAM_WORDS, false, null, false, offered).map((item) => item.id)

    expect(ids(false)).not.toContain('new-diagram')
    expect(ids(true).indexOf('new-diagram')).toBe(ids(true).indexOf('open') + 1)
  })

  it('is not offered for a draft the model does not hold yet', () => {
    const entry = elementMenuItems(DIAGRAM_WORDS, true, null, false, true).find((item) => item.id === 'new-diagram')

    expect(entry?.disabled).toBe(true)
    expect(entry?.hint).toContain('until it is saved')
  })
})
