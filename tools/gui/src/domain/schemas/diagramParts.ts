/**
 * A canvas session's picture (`POST /api/diagrams/{id}/parts/preview`): the stored diagram with the session's part
 * commands applied as Save applies them — its content, the SVG drawn from it, the type's findings — or the first
 * command the rules refuse.
 */
import { Schema } from 'effect'

export const DiagramPartFindingSchema = Schema.Struct({
  code: Schema.String,
  severity: Schema.Literal('error', 'warning', 'advice'),
  subjects: Schema.Array(Schema.String),
  message: Schema.String,
  /** Whether the stored diagram already gave it: such a finding never blocks Save. */
  stored: Schema.Boolean,
})
export type DiagramPartFinding = typeof DiagramPartFindingSchema.Type

export const DiagramPartRefusalSchema = Schema.Struct({
  command: Schema.Number,
  op: Schema.String,
  code: Schema.String,
  message: Schema.String,
  subjects: Schema.Array(Schema.String),
})

/** A candidate step judged on top of the session (AC-17): refused, or the findings it would add. */
export const DiagramPartCandidateJudgementSchema = Schema.Struct({
  key: Schema.String,
  refused: Schema.Boolean,
  findings: Schema.Array(DiagramPartFindingSchema),
})

/**
 * One place the session's picture breaks a layout rule: the rule, the records whose shapes it concerns — for a note
 * against a card, that card — and where each shape no record draws is (the note itself).
 */
export const DiagramLayoutBreachSchema = Schema.Struct({
  defect: Schema.String,
  nodes: Schema.Array(Schema.String),
  areas: Schema.Array(Schema.Struct({ left: Schema.Number, top: Schema.Number, right: Schema.Number,
    bottom: Schema.Number })),
})
export type DiagramLayoutBreach = typeof DiagramLayoutBreachSchema.Type

export const DiagramPartsPreviewSchema = Schema.Struct({
  diagram_entities: Schema.NullOr(Schema.Record({ key: Schema.String, value: Schema.Unknown })),
  svg: Schema.NullOr(Schema.String),
  warnings: Schema.Array(Schema.String),
  findings: Schema.Array(DiagramPartFindingSchema),
  refusal: Schema.NullOr(DiagramPartRefusalSchema),
  /** The steps a deletion left without their flow (Q6): the session goes on, Save waits until none is left. */
  loose_ends: Schema.Array(Schema.String),
  /** Each candidate the request named, judged on top of the session, in the order asked (AC-17). */
  judged: Schema.Array(DiagramPartCandidateJudgementSchema),
  /** Whether the picture is drawn from a layout — the one Save would store — rather than PlantUML's arrangement. */
  laid_out: Schema.Boolean,
  /** Where the picture breaks a layout rule, on a type laid out on the canvas: what *Check layout* marks (CC-L3). */
  layout_breaches: Schema.Array(DiagramLayoutBreachSchema),
})
export type DiagramPartsPreview = typeof DiagramPartsPreviewSchema.Type
