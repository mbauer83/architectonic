/**
 * The picture a candidate is read on, with the candidate drawn as it composes (`drawnCommands`): what it
 * creates, renames and links drawn by the diagram editor's own composition and preview, so a read canvas
 * shows what the sketching canvas showed. The one composer of that picture for every reader of a candidate —
 * its page, a comparison and the stress workspace.
 *
 * It is composed over the picture its comparison was served with, always through the candidate's own picture
 * (`candidates.picture`): read on the stored diagram that picture is, or — for a view generated from what the
 * candidate reads over, or no picture at all yet — from where the candidate's picture starts, which is exactly
 * that. Never through a stored diagram's own preview: that stands for a save into the diagram and refuses a
 * diagram drawn by hand, and a candidate is recorded, not saved into any picture.
 * Where the candidate changes nothing the picture draws, the picture is the one its comparison was served
 * with. A preview the server refuses leaves that picture standing too: the read never fails on it.
 *
 * The served picture is shown at once, but it is not the candidate: until the composed one arrives (a
 * render, so a second or more) it draws a renamed element under its old name and nothing the candidate
 * creates. `composing` says so, for the canvas to show it as still loading rather than as the candidate.
 */
import { type ShallowRef, shallowRef, watch } from 'vue'
import { Effect } from 'effect'
import type { PictureContext } from '../../domain'
import type { CandidateComparison } from '../../domain/schemas/candidates'
import type { LayoutGeometry } from '../../domain/schemas/diagramLayoutGeometry'
import { composedOver, drawnCommands } from '../../domain/candidates/candidateDrawing'
import { arrangedBy, layoutOf } from '../../domain/layout/arrangementLayout'
import { composeCanvas } from '../../domain/layout/canvasComposition'
import { candidatePicture } from './pictureSource'

/** What the candidate's picture reads through (`pictureSource`). */
export type ComposedDrawingAccess = Parameters<typeof candidatePicture>[0]

/** The picture a candidate is read on, and whether it is still being drawn as the candidate composes. */
export interface ComposedDrawing {
  readonly drawing: ShallowRef<LayoutGeometry | null>
  /** True while the picture shown is the served one and the candidate's composition is still being drawn. */
  readonly composing: ShallowRef<boolean>
}

export function useComposedDrawing(
  svc: ComposedDrawingAccess, comparison: () => CandidateComparison | null,
): ComposedDrawing {
  const drawing = shallowRef<LayoutGeometry | null>(null)
  const composing = shallowRef(false)

  const composed = async (read: CandidateComparison, base: LayoutGeometry | null): Promise<LayoutGeometry | null> => {
    const diagram = base?.artifact_id || undefined
    const source = candidatePicture(svc, () => read.candidate, () => diagram)
    const context: PictureContext = await Effect.runPromise(source.context())
    const membership = composedOver(context.diagram, base)
    const commands = drawnCommands(read.view, {
      entities: context.entities, connections: context.connections, undrawn: context.candidate_connections,
    })
    if (!membership || !commands.length) return base
    // Drawn with the options the start states (a generated view states its type boxes), as the start was drawn.
    const options = membership.rendering_options ? { options: membership.rendering_options } : {}
    const { preview } = composeCanvas(membership, { commands, ...options }, new Set())
    // A picture arranged by hand stays as arranged; what the candidate adds is placed beside its neighbours.
    const arrangement = base?.layout ? { arrangement: layoutOf(base, arrangedBy(base, base.layout)) } : {}
    return Effect.runPromise(source.preview({ ...preview, ...arrangement }))
  }

  watch(comparison, async (read) => {
    const base = read?.drawing ?? null
    drawing.value = base
    composing.value = !!read
    if (!read) return
    const drawn = await composed(read, base).catch(() => base)
    if (comparison() !== read) return
    drawing.value = drawn
    composing.value = false
  }, { immediate: true })

  return { drawing, composing }
}
