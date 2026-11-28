/**
 * `Alt`+↑↓ on a step (AC-29): it changes places with the step before or after it along a plain chain — each with one
 * way in and one way on — and the flow is bridged where it left: `P → S → N → M` becomes `P → N → S → M`. Anywhere
 * else (a branch, a join, the start or the end of the flow) the move is refused with the reason: a key never moves a
 * step into or out of an arm. The connections keep their kinds; the steps keep their lanes.
 */
import type { StructureLink } from '../../../domain/structureOffers'
import type { PartCommand } from '../../../ports/diagramWriteBodies'
import type { CanvasSession, CanvasStep } from '../../lib/structureCanvases'
import { ARMS, flowsFrom, flowsInto, named } from './activityContent'

interface PlainStep { readonly into: StructureLink; readonly out: StructureLink }

const only = (links: readonly StructureLink[]): StructureLink | null =>
  (links.length === 1 && !ARMS.includes(links[0].connection) ? links[0] : null)

/** The one plain flow into and out of a step, or null where it has another shape. */
export const plain = (session: CanvasSession, node: string): PlainStep | null => {
  const into = only(flowsInto(session.content, node))
  const out = only(flowsFrom(session.content, node))
  return into && out ? { into, out } : null
}

/** A flow of `like`'s kind from `source` to `target`. */
export const flow = (session: CanvasSession, like: StructureLink, source: string, target: string): PartCommand =>
  ({ op: 'diagram.part.connect', link: session.mint(`${source}-flow`), connection: like.connection, source, target })

/** `first` and then `second` along plain flows change places, the flow bridged around them; null where they cannot. */
const swapped = (session: CanvasSession, first: string, second: string): readonly PartCommand[] | null => {
  const a = plain(session, first)
  const b = plain(session, second)
  if (!a || !b || a.out.id !== b.into.id) return null
  return [
    ...[a.into, a.out, b.out].map((link): PartCommand => ({ op: 'diagram.part.disconnect', link: link.id })),
    flow(session, a.into, a.into.source, second),
    flow(session, a.out, second, first),
    flow(session, b.out, first, b.out.target),
  ]
}

export const shiftAlongFlow = (session: CanvasSession, node: string, down: boolean): CanvasStep => {
  const around = plain(session, node)
  const other = around ? (down ? around.out.target : around.into.source) : null
  const commands = other ? (down ? swapped(session, node, other) : swapped(session, other, node)) : null
  const name = `‘${named(session, node)}’`
  const way = down ? 'after' : 'before'
  return commands
    ? { commands, says: `${name} ${way} ‘${named(session, other)}’ — the flow is joined where it left` }
    : { refused: `${name} moves along a plain chain only: a branch, a join or an end is ${way} it` }
}
