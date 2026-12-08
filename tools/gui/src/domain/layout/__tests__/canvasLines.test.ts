/**
 * A line on a canvas taken off the drawing, or its relation deleted from the model (B201, owner's rule of
 * 2026-12-08): removing a line removes only the drawing and Save writes no model change; deleting it is a
 * command Save writes, and a relation the session created is simply not created. Either way the diagram
 * the session saves draws it no more.
 */
import { describe, expect, it } from 'vitest'
import type { DrawnMembership } from '../diagramMembership'
import { composeCanvas, relationsDrawn } from '../canvasComposition'
import { type CanvasLines, relationsGone, withRelationDeleted, withoutLine } from '../canvasLines'
import type { PictureContext } from '../..'

const A = 'APP@1700000000.AAAAAA.a'
const B = 'APP@1700000000.BBBBBB.b'
const C = 'APP@1700000000.CCCCCC.c'
const SERVES = `${A}---${B}@@archimate-serving`
const FLOWS = `${B}---${C}@@archimate-flow`
const none: CanvasLines = {}
const lines = (content: CanvasLines): CanvasLines => content
const drawn: DrawnMembership = {
  diagram_type: 'archimate-application', name: 'D', entity_ids: [A, B, C], connection_ids: [SERVES, FLOWS],
}

describe('a line taken off the drawing', () => {
  it('leaves the diagram drawing the rest, and asks nothing of the model', () => {
    const state = withoutLine(none, SERVES)
    const { write } = composeCanvas(drawn, state, new Set())
    expect(write.connection_ids).toEqual([FLOWS])
    expect(state.commands ?? []).toEqual([])
    expect(write.entity_ids).toEqual([A, B, C])
  })

  it('is one the session drew only, then simply not drawn', () => {
    const state = withoutLine(lines({ drawnRelations: [SERVES] }), SERVES)
    expect(state.drawnRelations).toEqual([])
    expect(state.undrawnRelations).toBeUndefined()
  })

  it('is offered to be drawn again', () => {
    const context = { connections: [], diagram: { connection_ids_used: [SERVES, FLOWS] } } as unknown as PictureContext
    expect(relationsDrawn(context, withoutLine(none, SERVES)).size).toBe(1)
  })
})

describe('a relation deleted from the model', () => {
  it('is a command Save writes, and the diagram draws it no more', () => {
    const state = withRelationDeleted(lines({ undrawnRelations: [SERVES] }), SERVES)
    expect(state.commands).toEqual([{ op: 'model.relation.delete', artifact_id: SERVES }])
    expect(state.undrawnRelations).toEqual([])
    expect(composeCanvas(drawn, state, new Set()).write.connection_ids).toEqual([FLOWS])
    expect([...relationsGone(state)]).toHaveLength(1)
  })

  it('takes its pending edits with it, and one the session created is not created', () => {
    const edited = withRelationDeleted(lines({ commands: [
      { op: 'model.relation.edit', artifact_id: SERVES, description: 'x', src_multiplicity: '', tgt_multiplicity: '' },
    ] }), SERVES)
    expect(edited.commands).toEqual([{ op: 'model.relation.delete', artifact_id: SERVES }])
    const created = withRelationDeleted(lines({ commands: [
      { op: 'model.relation.create', artifact_id: FLOWS, description: '', src_multiplicity: '', tgt_multiplicity: '' },
    ] }), FLOWS)
    expect(created.commands).toEqual([])
  })
})
