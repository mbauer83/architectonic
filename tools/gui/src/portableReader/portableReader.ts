/**
 * The reader of a portable diagram file (B101): the diagram page's reader, without the product around it.
 *
 * Built as a second entry (`vite.reader.config.ts`) and inlined by the server into each file, where it is
 * the only script the file's policy lets run. It reads the file's data, finds the picture's elements by the
 * map the diagram page uses (`resolveElementMap`), and then does what the page's reader does: a selection
 * dims what it does not reach along what the page's reading of the type follows (`reachOf`, `paintReading`),
 * the reach is set each way, flow is shown where the type offers it, and the keyboard reads the picture as the
 * page's does (`readingKeyboard`).
 *
 * It reaches nothing outside the file, and writes stored text only as text.
 */
import { DEFAULT_REACH, reachOf, type Reach } from '../domain/diagramReading'
import { paintReading, type FlowOf } from '../ui/lib/diagramReadingPaint'
import { neutralizeSentinelLink } from '../ui/lib/diagramViewerExtensions'
import { readerPrefersReducedMotion } from '../ui/lib/motionPreference'
import { readingKeydown, readingStops } from '../ui/lib/readingKeyboard'
import type { Extent } from '../domain/layout/geometry'
import {
  flowOfferedBy, portableReadingFrom, readPortablePicture, type PortableElement,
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

  const { nodes, edges, relations, ends } = readPortablePicture(svg, reading)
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
    const reached = reachOf(selected, relations, reach, ends)
    const lit = new Set([...selected, ...reached.incoming, ...reached.outgoing])
    const flow = flowOn && flowOfferedBy(reading, reducedMotion) && selected.length > 0
      ? new Map(relations.flatMap((relation): [string, FlowOf][] => (reached.relations.has(relation.id)
        ? [[relation.id, { directed: relation.directed, target: nodes.get(relation.target) ?? [] }]] : [])))
      : null
    paintReading(svg, nodes, edges, selected.length > 0 ? { lit, relations: reached.relations, flow } : null)
    for (const [id, elements] of nodes) {
      for (const element of elements) element.classList.toggle('svg-selected', selected.includes(id))
    }
    renderPanel(panel, {
      selected: elementsOf(selected), incoming: elementsOf(reached.incoming), outgoing: elementsOf(reached.outgoing),
      reach, flowOn, flowOffered: flowOfferedBy(reading, reducedMotion), follows: reading.reading?.reach ?? '', terms,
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
