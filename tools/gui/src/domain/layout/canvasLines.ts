/**
 * A line on a canvas, taken off the drawing or deleted from the model (B201, owner's rule of 2026-12-08).
 *
 * Removing a line removes only the drawing: the relation stays in the model and on every other diagram,
 * and the session can draw it again. Deleting it from the model is a command of its own, written at Save
 * (`model.relation.delete`), which takes it out of every diagram that draws it; a relation this session
 * created is simply not created. Either way this diagram draws it no more.
 */
import type { CanvasCommand } from '../../ports/diagramWriteBodies'
import { stableConnectionId } from '../artifactId'

/** What of a session's content says which relations it draws. */
export interface CanvasLines {
  readonly commands?: readonly CanvasCommand[]
  /** Relations the model holds, drawn on the diagram in this session. */
  readonly drawnRelations?: readonly string[]
  /** Relations taken off the diagram in this session: they stay in the model. */
  readonly undrawnRelations?: readonly string[]
}

const same = (id: string) => (other: string) => stableConnectionId(other) === stableConnectionId(id)

/** *content* with the relation *id* no longer drawn on the diagram; the model keeps it. */
export const withoutLine = <C extends CanvasLines>(content: C, id: string): C => {
  const drawnHere = (content.drawnRelations ?? []).some(same(id))
  return drawnHere
    ? { ...content, drawnRelations: (content.drawnRelations ?? []).filter((one) => !same(id)(one)) }
    : { ...content, undrawnRelations: [...(content.undrawnRelations ?? []).filter((one) => !same(id)(one)), id] }
}

/**
 * *content* with the relation *id* deleted from the model at Save. One this session creates is not created,
 * with whatever else it proposed about it; one the model holds is deleted, its pending edits with it.
 */
export const withRelationDeleted = <C extends CanvasLines>(content: C, id: string): C => {
  const commands = content.commands ?? []
  const about = (command: CanvasCommand) => same(id)(command.artifact_id)
  const created = commands.some((one) => one.op === 'model.relation.create' && about(one))
  const kept = commands.filter((one) => !about(one))
  const lines = withoutLine(content, id)
  return {
    ...lines,
    undrawnRelations: (lines.undrawnRelations ?? []).filter((one) => !same(id)(one)),
    commands: created ? kept : [...kept, { op: 'model.relation.delete', artifact_id: id }],
  }
}

/** The relations *content* no longer draws, by stable id: taken off the diagram, or deleted from the model. */
export const relationsGone = (content: CanvasLines): ReadonlySet<string> => new Set([
  ...content.undrawnRelations ?? [],
  ...(content.commands ?? []).flatMap((one) => (one.op === 'model.relation.delete' ? [one.artifact_id] : [])),
].map(stableConnectionId))
