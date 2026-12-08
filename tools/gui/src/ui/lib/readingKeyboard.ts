import type { Extent } from '../../domain/layout/geometry'
import { ARROW_DIRECTIONS, inReadingOrder, nearestTowards } from '../../domain/layout/keyboardReach'
import { pictureExtentOf } from './svgExtent'

/**
 * Reading a diagram without a pointer (B97), on any page that shows a rendered picture: the diagram page
 * (`useReadingKeyboard`) and a portable file's reader, which has no framework. The canvas is one `Tab`
 * stop; `Enter` or an arrow goes in to the elements, and the arrows then move to the nearest element that
 * way. `Enter` selects the focused element and the reading starts; `Shift`+`Enter` adds it or takes it
 * away. `F` frames the reading. `Esc` clears the selection, and pressed again leaves the elements.
 *
 * Each element is focusable in reading order and announced by name, type and position, and the window
 * follows the focus. Focus and selection are different states and are drawn differently.
 */

/** One element as the keyboard reaches it: where it is drawn, its drawing, and how it is announced. */
export interface ReadingStop {
  readonly id: string
  readonly element: SVGGraphicsElement
  readonly box: Extent
}

/** How an element is announced: its name and type, and whether it is a draft (03·4). */
export type DescribeElement = (id: string) => { name: string; type: string; draft?: boolean } | null

/** The stops of a picture's elements, in reading order, each made focusable and announced. */
export const readingStops = (
  nodes: ReadonlyMap<string, readonly Element[]>, describe: DescribeElement,
): ReadingStop[] => {
  const stops = [...nodes].flatMap(([id, elements]) => {
    const element = elements.find((one): one is SVGGraphicsElement => one instanceof SVGGraphicsElement)
    const box = element ? pictureExtentOf(element) : null
    return element && box ? [{ id, element, box }] : []
  }).sort((one, other) => inReadingOrder(one.box, other.box))
  stops.forEach((stop, index) => {
    const about = describe(stop.id)
    stop.element.setAttribute('tabindex', '-1')
    stop.element.setAttribute('role', 'button')
    stop.element.setAttribute('data-reading-stop', '')
    stop.element.setAttribute('aria-label',
      `${about?.name ?? stop.id}, ${about?.type ?? 'element'}${about?.draft ? ', draft' : ''}, `
      + `${index + 1} of ${stops.length}`)
  })
  return stops
}

/** What the keys act on: the stops as they are now, and what the page does with a key. */
export interface ReadingKeys {
  stops: () => readonly ReadingStop[]
  enabled: () => boolean
  hasSelection: () => boolean
  select: (id: string, additive: boolean) => void
  clear: () => void
  frame: () => void
  reveal: (box: Extent) => void
  /** Leave the elements for the canvas itself. */
  leave: () => void
}

/** The handler of a picture's `keydown`. */
export const readingKeydown = (keys: ReadingKeys) => (event: KeyboardEvent): void => {
  if (!keys.enabled() || event.ctrlKey || event.metaKey || event.altKey) return
  const stops = keys.stops()
  const at = stops.find((stop) => stop.element === document.activeElement) ?? null
  const focusStop = (stop: ReadingStop | undefined | null) => {
    if (!stop) return
    stop.element.focus({ preventScroll: true })
    keys.reveal(stop.box)
  }
  const direction = ARROW_DIRECTIONS[event.key]
  if (direction) {
    event.preventDefault()
    focusStop(at ? nearestTowards(at.box, stops.filter((stop) => stop !== at), direction) : stops[0])
  } else if (event.key === 'Enter') {
    event.preventDefault()
    if (at) keys.select(at.id, event.shiftKey)
    else focusStop(stops[0])
  } else if (event.key === 'Escape') {
    if (keys.hasSelection()) keys.clear()
    else if (at) keys.leave()
    else return
    event.preventDefault()
  } else if ((event.key === 'f' || event.key === 'F') && keys.hasSelection()) {
    event.preventDefault()
    keys.frame()
  }
}
