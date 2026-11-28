/**
 * How a diagram type is arranged on the canvas, as its declaration says (plan §3.2 `Arrangement`), and what that
 * means for the canvas core — which names no type and asks this instead.
 *
 * - `free`: positions are free and kept in the layout block (ArchiMate, data-type). Shapes move; the layout
 *   controls (*Automatic layout* / *Arranged by hand*, *Check layout*, *Return to automatic boxes*) are shown.
 * - `ordinal`: positions are array indices along declared axes (sequence). Nothing moves freely.
 * - `banded-flow`: bands side by side, content placed by the flow (activity). Nothing moves freely.
 *
 * Owner 2026-11-27: no label or button about layout where arrangement is not free, and nothing explains its
 * absence. A type on the canvas that declares no arrangement is arranged freely, as the canvas has always done.
 */
import type { StructureArrangement } from './schemas/diagramStructure'

export type ArrangementKind = StructureArrangement['arrangement']

export interface ArrangementPolicy {
  readonly kind: ArrangementKind
  /** Whether a shape may be put anywhere, and the layout is stored. */
  readonly movesFreely: boolean
  /** Whether the edit bar shows anything about layout. */
  readonly showsLayoutControls: boolean
  /** The kind each declared axis orders, where order is the layout. */
  readonly axes: Readonly<Record<string, string>>
  /**
   * Whether anywhere in a place means its nearest insertion point (a lifeline's stem holds only its slots), or only
   * where a hover "+" would show — a band holds its flows' "+"s and room of its own, where the band itself is meant
   * (its menu: "Object node here").
   */
  readonly pointsFillTheirPlace: boolean
}

export const arrangementPolicy = (arrangement: StructureArrangement | null): ArrangementPolicy => {
  const declared = arrangement ?? { arrangement: 'free' }
  switch (declared.arrangement) {
    case 'free':
      return { kind: 'free', movesFreely: true, showsLayoutControls: true, axes: {}, pointsFillTheirPlace: true }
    case 'ordinal': return { kind: 'ordinal', movesFreely: false, showsLayoutControls: false, axes: declared.axes,
      pointsFillTheirPlace: true }
    case 'banded-flow': return { kind: 'banded-flow', movesFreely: false, showsLayoutControls: false,
      axes: { x: declared.band }, pointsFillTheirPlace: false }
  }
}
