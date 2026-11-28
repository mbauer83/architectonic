/**
 * Where a structure canvas session has put things, for a type laid out freely on the canvas (DT-28): the layout
 * steps of its one undo history, folded into what the server is asked to draw and what Save stores.
 *
 * A step places shapes, states how lines run, or returns the diagram to automatic layout, which sets every earlier
 * placement and the stored layout aside. The server takes the picture over at the first placement
 * (`diagram_layout_reconciliation`), so a step states only what moved. Names no type.
 */
import type { LayoutPatch } from '../../ports/DiagramLayoutRepository'
import type { Route } from './orthogonal'

/** A shape's top-left corner on the picture, and its size where it is sized, in whole picture units. */
export interface PlacedAt { readonly x: number; readonly y: number; readonly w?: number; readonly h?: number }

/**
 * A step either places shapes — each by the id of the record it draws — and states how lines run — each by the key
 * its route is stated under, the whole route (DT-28: a segment moved, a label or an end's text dragged) — or returns
 * the diagram to automatic layout.
 */
export type LayoutStep =
  | { readonly kind: 'place'; readonly elements: Readonly<Record<string, PlacedAt>>
    readonly relations?: Readonly<Record<string, Route>> }
  | { readonly kind: 'automatic' }

/** The session's layout as one statement: whether the stored layout is set aside, and what is placed since. */
export interface SessionLayout {
  readonly automatic: boolean
  readonly elements: Readonly<Record<string, PlacedAt>>
  readonly relations: Readonly<Record<string, Route>>
}

const NONE: SessionLayout = { automatic: false, elements: {}, relations: {} }

/** The steps' layout, in order: a placement over what came before, *automatic* starting again from nothing. */
export const sessionLayout = (steps: readonly (LayoutStep | undefined)[]): SessionLayout =>
  steps.reduce<SessionLayout>((now, step) => (step === undefined ? now
    : step.kind === 'automatic' ? { ...NONE, automatic: true }
      : { ...now, elements: { ...now.elements, ...step.elements },
        relations: { ...now.relations, ...step.relations } }), NONE)

/** Whether the session changed the layout at all. */
export const changesLayout = (layout: SessionLayout): boolean =>
  layout.automatic || Object.keys(layout.elements).length > 0 || Object.keys(layout.relations).length > 0

const section = <Stated>(entries: Readonly<Record<string, Stated>>, key: string): LayoutPatch =>
  (Object.keys(entries).length === 0 ? {}
    : { [key]: Object.fromEntries(Object.entries(entries).map(([one, value]) => [one, { value }])) })

/** The layout patch that states the placements and the routes, as the server's layout patch takes them. */
export const layoutPatchOf = (layout: SessionLayout): LayoutPatch =>
  ({ ...section(layout.elements, 'elements'), ...section(layout.relations, 'relations') })

/** A placement of one shape, moved by `dx`, `dy` from where `box` is drawn, to whole picture units. */
export const placedFrom = (box: { readonly x: number; readonly y: number }, dx: number, dy: number): PlacedAt =>
  ({ x: Math.round(box.x + dx), y: Math.round(box.y + dy) })
