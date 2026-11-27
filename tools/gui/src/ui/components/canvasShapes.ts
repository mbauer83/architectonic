/** One group of the Shapes panel: its heading (none for an ungrouped run) and its kinds, each with its words. */
export interface ShapeGroup {
  readonly key: string
  readonly heading: string | null
  readonly kinds: readonly { readonly kind: string; readonly label: string }[]
}

/** Where on the screen a drag was released. */
export interface DropPoint {
  readonly clientX: number
  readonly clientY: number
}

/** What a canvas answers about a drop: whether a type may go there, and creating it there. */
export interface ShapesDropTarget {
  readonly admitsAt: (point: DropPoint, type: string, domain: string) => boolean
  readonly createAt: (point: DropPoint, type: string) => void
}
