// @vitest-environment jsdom
//
// The canvas's relation dialog marks a derived type as every other relationship editor does: by the one
// mark, with what the type stands for.
import { describe, expect, it } from 'vitest'
import { createApp, h, nextTick } from 'vue'
import CanvasRelationForm from '../CanvasRelationForm.vue'

const mounted = async (editing: boolean) => {
  const host = document.createElement('div')
  document.body.appendChild(host)
  createApp({
    render: () => h(CanvasRelationForm, {
      source: 'Record', target: 'Repository', inModel: [], editing,
      options: [
        { type: 'archimate-association', derived: false, follows: '' },
        { type: 'archimate-flow', derived: true, follows: 'function serving business-object' },
      ],
      kind: 'archimate-flow', drawing: '', srcCount: '', tgtCount: '', description: '', label: '',
    }),
  }).mount(host)
  await nextTick()
  return host
}

describe('the relation dialog of the canvas', () => {
  it('marks a derived type among those to create, and no other', async () => {
    const host = await mounted(false)
    const choices = [...host.querySelectorAll('.rel-choice')]

    expect(choices).toHaveLength(2)
    expect(choices[0].querySelector('[data-testid="derived-mark"]')).toBeNull()
    const mark = choices[1].querySelector('[data-testid="derived-mark"]')
    expect(mark?.getAttribute('title')).toContain('function serving business-object')
  })

  it('marks the derived type of a relation being edited', async () => {
    const host = await mounted(true)

    expect(host.querySelector('[data-first] [data-testid="derived-mark"]')).not.toBeNull()
  })
})
