/**
 * The reader of a portable diagram file (B101): the diagram page's reader, without the product around it.
 *
 * Built as a second entry (`vite.reader.config.ts`) and inlined by the server into each file, where it is
 * the only script the file's policy lets run. It reads the file's data, finds the picture's elements by the
 * map the diagram page uses (`resolveElementMap`), and then does what the page's reader does: a selection
 * dims what it does not reach along the drawn relations (`reachOf`, `paintReading`), the reach is set each
 * way, flow can be shown, and the keyboard reads the picture as the page's does (`readingKeyboard`).
 *
 * It reaches nothing outside the file, and writes stored text only as text.
 */
import { DEFAULT_REACH, reachOf, type Reach } from '../domain/diagramReading'
import { registerActivityElementMap } from '../ui/diagram-types/activity/activityElementMapping'
import { registerC4ElementMaps } from '../ui/diagram-types/c4/c4ElementMapping'
import { registerSequenceElementMap } from '../ui/diagram-types/sequence/sequenceElementMapping'
import { paintReading, type FlowOf } from '../ui/lib/diagramReadingPaint'
import { neutralizeSentinelLink, resolveElementMap } from '../ui/lib/diagramViewerExtensions'
import { readerPrefersReducedMotion } from '../ui/lib/motionPreference'
import { readingKeydown, readingStops } from '../ui/lib/readingKeyboard'
import type { Extent } from '../domain/layout/geometry'
import {
  mapContextOf, portableReadingFrom, readingRelations, withRelationsAsDrawn, type PortableElement,
} from './portableReading'
import { renderPanel } from './readerPanel'
import './reader.css'

const start = (): void => {
  const data = document.getElementById('pr-data')
  const host = document.getElementById('pr-picture')
  const panel = document.getElementById('pr-panel')
  const svg = host?.querySelector('svg')
  if (!data || !host || !panel || !svg) return
  const reading = portableReadingFrom(data.textContent ?? '{}')
  const terms = document.querySelector('.pr-terms')?.textContent ?? ''

  registerC4ElementMaps()
  registerSequenceElementMap()
  registerActivityElementMap()
  const relations = readingRelations(reading)
  const found = resolveElementMap(reading.diagram_type, svg, mapContextOf(reading))
  const { nodes, edges } = withRelationsAsDrawn(found, relations)
  for (const anchor of Array.from(svg.querySelectorAll<SVGAElement>('a'))) neutralizeSentinelLink(anchor)

  const byId = new Map(reading.elements.map((element) => [element.artifact_id, element]))
  const elementsOf = (ids: readonly string[]): PortableElement[] => ids.flatMap((id) => byId.get(id) ?? [])
  const reducedMotion = readerPrefersReducedMotion()
  let selected: string[] = []
  let reach: Reach = DEFAULT_REACH
  let flowOn = false

  const reveal = (box: Extent): void => {
    const shown = svg.getBoundingClientRect().width
    const scale = shown / (svg.viewBox.baseVal.width || shown || 1)
    host.scrollTo({
      left: ((box.left + box.right) / 2) * scale - host.clientWidth / 2,
      top: ((box.top + box.bottom) / 2) * scale - host.clientHeight / 2,
      behavior: reducedMotion ? 'auto' : 'smooth',
    })
  }
  const stops = readingStops(nodes, (id) => {
    const element = byId.get(id)
    return element ? { name: element.name, type: element.artifact_type } : null
  })

  const show = (): void => {
    const reached = reachOf(selected, relations, reach)
    const lit = new Set([...selected, ...reached.incoming, ...reached.outgoing])
    const flow = flowOn && selected.length > 0
      ? new Map(relations.flatMap((relation): [string, FlowOf][] => (reached.relations.has(relation.id)
        ? [[relation.id, { directed: relation.directed, target: nodes.get(relation.target) ?? [] }]] : [])))
      : null
    paintReading(svg, nodes, edges, selected.length > 0 ? { lit, relations: reached.relations, flow } : null)
    for (const [id, elements] of nodes) {
      for (const element of elements) element.classList.toggle('svg-selected', selected.includes(id))
    }
    renderPanel(panel, {
      selected: elementsOf(selected), incoming: elementsOf(reached.incoming), outgoing: elementsOf(reached.outgoing),
      reach, flowOn, flowOffered: !reducedMotion, terms,
    }, {
      select: (id) => select(id, false),
      reach: (next) => { reach = next; show() },
      toggleFlow: () => { flowOn = !flowOn; show() },
    })
  }
  const select = (id: string, additive: boolean): void => {
    selected = !additive ? [id] : selected.includes(id) ? selected.filter((one) => one !== id) : [...selected, id]
    show()
  }
  const clear = (): void => { selected = []; show() }

  for (const [id, elements] of nodes) {
    for (const element of elements) {
      element.addEventListener('click', (event) => {
        event.stopPropagation()
        select(id, (event as MouseEvent).shiftKey)
      })
    }
  }
  svg.addEventListener('click', clear)
  host.addEventListener('keydown', readingKeydown({
    stops: () => stops,
    enabled: () => true,
    hasSelection: () => selected.length > 0,
    select,
    clear,
    frame: () => {
      const first = stops.find((stop) => selected.includes(stop.id))
      if (first) reveal(first.box)
    },
    reveal,
    leave: () => host.focus({ preventScroll: true }),
  }))
  show()
}

start()
