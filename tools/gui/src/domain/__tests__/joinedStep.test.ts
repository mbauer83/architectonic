/**
 * A name typed in place joins the step that created the part (SQ-2): the edit folds into the create, so the change
 * list says one thing and one undo takes both back; an edit of anything else follows the step.
 */
import { describe, expect, it } from 'vitest'
import { joinedStep } from '../partCommands'

const create = { op: 'diagram.part.create', node: 'l1', kind: 'lifeline', at: { index: 2 },
  fields: { label: 'Lifeline 1' } } as const

describe('joining commands to a step', () => {
  it('folds an edit of the node the step creates into its create', () => {
    expect(joinedStep([create], [{ op: 'diagram.part.edit', node: 'l1',
      fields: { label: 'Index Builder', participant_type: 'control' } }]))
      .toEqual([{ ...create, fields: { label: 'Index Builder', participant_type: 'control' } }])
  })

  it('drops a field the edit sets to null', () => {
    expect(joinedStep([create], [{ op: 'diagram.part.edit', node: 'l1', fields: { label: null } }]))
      .toEqual([{ ...create, fields: {} }])
  })

  it('appends an edit of another node, and any other command', () => {
    const other = { op: 'diagram.part.edit', node: 'x', fields: { label: 'X' } } as const
    const remove = { op: 'diagram.part.remove', node: 'y' } as const

    expect(joinedStep([create], [other, remove])).toEqual([create, other, remove])
  })
})
