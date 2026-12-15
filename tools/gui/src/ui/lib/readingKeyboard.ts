import { connectionTypeLabel } from '../../domain/connectionTypeLabel'
import type { Extent } from '../../domain/layout/geometry'
import { ARROW_DIRECTIONS, inReadingOrder, nearestTowards } from '../../domain/layout/keyboardReach'
import type { Lines } from './connectionLines'
import { RELATION_WORDS } from './readingWords'
import { pictureExtentOf } from './svgExtent'

/**
 * Reading a diagram without a pointer (B97), on any page that shows a rendered picture: the diagram page
 * (`useReadingKeyboard`) and a portable file's reader, which has no framework. The canvas is one `Tab`
 * stop; `Enter` or an arrow goes in to the elements, and the arrows then move to the nearest element that
 * way — elements only. `Enter` selects the focused element and the reading starts; `Shift`+`Enter` adds it or
 * takes it away. `F` frames the reading. `Esc` clears the selection, and pressed again leaves the elements.
 *
 * From a focused element, `R` steps through that element's relations (`Shift`+`R` backwards), each announced
 * by its relation words, its other end and its place: "serving, CLI Interface, 1 of 5". On a relation, `Enter`
 * selects it, `F` frames its line, and `Esc` returns to the element. Each element is focusable in reading order
 * and announced by name, type and position, and the window follows the focus. Focus and selection are different
 * states and are drawn differently.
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

/** What a relation is announced by: its type, and its two ends by id and by name. */
export interface AnnouncedRelation {
  readonly artifact_id: string
  readonly conn_type: string
  readonly source: string
  readonly target: string
  readonly source_name: string
  readonly target_name: string
}

/** What marks a stop as a relation's line, apart from the elements' stops. */
export const RELATION_STOP = 'data-reading-relation'

/** A relation the keyboard reaches, and the line it is reached at. */
export interface ReachedLine<C> { readonly relation: C, readonly group: SVGGElement }

/** A relation's line as the keyboard reaches it from one of its ends. */
export interface RelationStop extends ReadingStop {
  readonly relation: AnnouncedRelation
}

/**
 * The stops of the relations *lines* draws: each relation at the first line drawing it, in reading order, reached
 * from either of its ends with `R` rather than by the arrows. A relation drawn as an element of *nodes* too (a
 * message drawn as its arrow) is reached as the element. Each stop is marked `RELATION_STOP`, and announced on its
 * own by its type and its ends until it is reached from one of them. With them, the relation and line at each
 * stop, by relation id.
 */
export const relationStops = <C extends AnnouncedRelation>(
  lines: Lines<C>, nodes: ReadonlyMap<string, unknown>,
): { stops: RelationStop[], lineOf: ReadonlyMap<string, ReachedLine<C>> } => {
  const lineOf = new Map<string, ReachedLine<C>>()
  for (const [group, relation] of lines) {
    if (!nodes.has(relation.artifact_id) && !lineOf.has(relation.artifact_id)) {
      lineOf.set(relation.artifact_id, { relation, group })
    }
  }
  const stops = [...lineOf].flatMap(([id, { relation, group }]): RelationStop[] => {
    const box = pictureExtentOf(group)
    return box ? [{ id, element: group, box, relation }] : []
  }).sort((one, other) => inReadingOrder(one.box, other.box))
  for (const stop of stops) {
    stop.element.setAttribute('tabindex', '-1')
    stop.element.setAttribute('role', 'button')
    stop.element.setAttribute('data-reading-stop', '')
    stop.element.setAttribute(RELATION_STOP, '')
    stop.element.setAttribute('aria-label', `${connectionTypeLabel(stop.relation.conn_type)}, `
      + RELATION_WORDS.ends(stop.relation.source_name, stop.relation.target_name))
  }
  return { stops, lineOf }
}

/** The relations at the element *id*, in reading order. */
export const relationsAt = (relations: readonly RelationStop[], id: string): RelationStop[] =>
  relations.filter((stop) => stop.relation.source === id || stop.relation.target === id)

/** How a relation reached from the element *from* is announced: "serving, CLI Interface, 1 of 5". */
export const relationAnnouncement = (relation: AnnouncedRelation, from: string, place: number, of: number): string =>
  `${connectionTypeLabel(relation.conn_type)}, `
  + `${relation.source === from ? relation.target_name : relation.source_name}, ${place} of ${of}`

/** What the keys act on: the stops as they are now, and what the page does with a key. */
export interface ReadingKeys {
  /** The elements' stops, which the arrows move among. */
  stops: () => readonly ReadingStop[]
  /** The relations' stops, which `R` steps through from an element. */
  relations: () => readonly RelationStop[]
  enabled: () => boolean
  hasSelection: () => boolean
  select: (id: string, additive: boolean) => void
  clear: () => void
  frame: () => void
  /** Fit the window to *box*: a relation's line, framed from its stop. */
  frameBox: (box: Extent) => void
  reveal: (box: Extent) => void
  /** Leave the elements for the canvas itself. */
  leave: () => void
}

/** The handler of a picture's `keydown`. */
export const readingKeydown = (keys: ReadingKeys) => {
  /** The relation focused through `R`: the element it was reached from, and its place among that element's. */
  let stepping: { home: ReadingStop, at: number } | null = null

  const focusStop = (stop: ReadingStop | undefined | null) => {
    if (!stop) return
    stop.element.focus({ preventScroll: true })
    keys.reveal(stop.box)
  }
  const stepTo = (home: ReadingStop, at: number) => {
    const relations = relationsAt(keys.relations(), home.id)
    if (relations.length === 0) return
    const place = (at + relations.length) % relations.length
    const stop = relations[place]
    if (!stop) return
    stop.element.setAttribute('aria-label', relationAnnouncement(stop.relation, home.id, place + 1, relations.length))
    stepping = { home, at: place }
    focusStop(stop)
  }
  /** Where a focused relation was reached from: by `R`, or — focused any other way — from its source. */
  const reachedFrom = (relation: RelationStop): { home: ReadingStop, at: number } | null => {
    if (stepping && relationsAt(keys.relations(), stepping.home.id)[stepping.at] === relation) return stepping
    const home = keys.stops().find((stop) => stop.id === relation.relation.source)
    return home ? { home, at: relationsAt(keys.relations(), home.id).indexOf(relation) } : null
  }
  const onRelation = (event: KeyboardEvent, home: ReadingStop, at: number, relation: ReadingStop): void => {
    if (event.key === 'r' || event.key === 'R') {
      event.preventDefault()
      stepTo(home, at + (event.shiftKey ? -1 : 1))
    } else if (event.key === 'Enter') {
      event.preventDefault()
      keys.select(relation.id, false)
    } else if (event.key === 'f' || event.key === 'F') {
      event.preventDefault()
      keys.frameBox(relation.box)
    } else if (event.key === 'Escape') {
      event.preventDefault()
      focusStop(home)
    } else {
      const direction = ARROW_DIRECTIONS[event.key]
      if (!direction) return
      event.preventDefault()
      focusStop(nearestTowards(home.box, keys.stops().filter((stop) => stop !== home), direction))
    }
  }
  return (event: KeyboardEvent): void => {
    if (!keys.enabled() || event.ctrlKey || event.metaKey || event.altKey) return
    const relation = keys.relations().find((stop) => stop.element === document.activeElement)
    const from = relation ? reachedFrom(relation) : null
    if (relation && from) {
      onRelation(event, from.home, from.at, relation)
      return
    }
    stepping = null
    const stops = keys.stops()
    const at = stops.find((stop) => stop.element === document.activeElement) ?? null
    const direction = ARROW_DIRECTIONS[event.key]
    if (direction) {
      event.preventDefault()
      focusStop(at ? nearestTowards(at.box, stops.filter((stop) => stop !== at), direction) : stops[0])
    } else if (event.key === 'Enter') {
      event.preventDefault()
      if (at) keys.select(at.id, event.shiftKey)
      else focusStop(stops[0])
    } else if ((event.key === 'r' || event.key === 'R') && at) {
      event.preventDefault()
      stepTo(at, event.shiftKey ? -1 : 0)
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
}
