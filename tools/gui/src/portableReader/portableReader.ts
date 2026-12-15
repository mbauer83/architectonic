/**
 * The reader of a portable diagram file (B101): the diagram page's reader, without the product around it.
 *
 * Built as a second entry (`vite.reader.config.ts`) and inlined by the server into each file, where it is
 * the only script the file's policy lets run. It reads the file's data, finds the picture's elements by the
 * map the diagram page uses (`resolveElementMap`), and then does what the page's reader does: a selection
 * dims what it does not reach along what the page's reading of the type follows (`reachOf`, `paintReading`),
 * the reach is set each way, flow is shown where the type offers it, and the keyboard reads the picture as the
 * page's does (`readingKeyboard`). A press on a relation's line selects it as on the page (`connectionLines`), and
 * the panel shows it as the page's sidebar does. The picture sits in the page's window (`pictureWindow`): it
 * opens as the page's does, zooms by the wheel or a trackpad's pinch, the zoom cluster and the keys, and pans
 * by a drag.
 *
 * It reaches nothing outside the file, and writes stored text only as text.
 */
import { DEFAULT_REACH, reachOf, type Reach } from '../domain/diagramReading'
import { paintReading, type FlowOf } from '../ui/lib/diagramReadingPaint'
import { neutralizeSentinelLink } from '../ui/lib/diagramViewerExtensions'
import { detectKeyScheme, isTypingIn, viewportKeyOf, type KeyScheme } from '../ui/lib/keyboardScheme'
import { readerPrefersReducedMotion } from '../ui/lib/motionPreference'
import { KEY_STEP, pictureWindow, wheelZoomListener, type Held } from '../ui/lib/pictureWindow'
import { panGesture } from '../ui/lib/pressGestures'
import { readingKeydown, readingStops } from '../ui/lib/readingKeyboard'
import { drawnExtentOf } from '../ui/lib/svgExtent'
import { listenToLines } from '../ui/lib/connectionLines'
import {
  flowOfferedBy, portableReadingFrom, readPortablePicture, type PortableElement, type PortableRelation,
} from './portableReading'
import { renderPanel, windowControls } from './readerPanel'
import './reader.css'

/** A number the window holds, which says so whenever it is written. */
const held = (initial: number, changed: () => void): Held => {
  let value = initial
  return {
    get value() { return value },
    set value(next: number) { value = next; changed() },
  }
}

const start = (): void => {
  const data = document.getElementById('pr-data')
  const host = document.getElementById('pr-picture')
  const panel = document.getElementById('pr-panel')
  const svg = host?.querySelector('svg')
  if (!data || !host || !panel || !svg) return
  const reading = portableReadingFrom(data.textContent ?? '{}')
  const terms = document.querySelector('.pr-terms')?.textContent ?? ''

  const { nodes, edges, ink, relations, ends, lines } = readPortablePicture(svg, reading)
  for (const anchor of Array.from(svg.querySelectorAll<SVGAElement>('a'))) neutralizeSentinelLink(anchor)

  // The window: the picture on a canvas that moves under it, the picture sized to the scale it is shown at.
  const canvas = document.createElement('div')
  canvas.className = 'pr-canvas'
  host.prepend(canvas)
  canvas.append(svg)
  let scheme: KeyScheme = 'qwerty'
  let whole = 1
  const moved = (): void => {
    canvas.style.transform = `translate(${view.tx.value}px, ${view.ty.value}px)`
    controls.show(view.scale.value, scheme)
  }
  const view = {
    scale: held(1, () => { picture.sizeSvgToScale(); moved() }), tx: held(0, moved), ty: held(0, moved),
    // Out as far as the whole picture, however large it is.
    least: () => whole,
  }
  const picture = pictureWindow(view, { container: () => host, picture: () => svg })
  const controls = windowControls(host, { zoomBy: picture.zoomBy, fitWhole: picture.fitWhole })
  host.addEventListener('wheel', wheelZoomListener(() => host, view), { passive: false })
  // A press may become a pan, which holds back the focus a press would give: the window takes it, so its keys
  // (Esc, the arrows, the zoom) answer after a click as before one.
  host.addEventListener('mousedown', () => host.focus({ preventScroll: true }))
  host.addEventListener('mousedown', panGesture(view).onMouseDown)
  void detectKeyScheme().then((detected) => { scheme = detected.scheme; moved() })
  host.addEventListener('keydown', (event) => {
    if (isTypingIn(event.target) || event.defaultPrevented) return
    const command = viewportKeyOf(event, scheme)
    if (command === null) return
    event.preventDefault()
    if (command === 'fit') picture.fitWhole()
    else picture.zoomBy(command === 'in' ? KEY_STEP : 1 / KEY_STEP)
  })

  const byId = new Map(reading.elements.map((element) => [element.artifact_id, element]))
  const elementsOf = (ids: readonly string[]): PortableElement[] => ids.flatMap((id) => byId.get(id) ?? [])
  const reducedMotion = readerPrefersReducedMotion()
  let selected: string[] = []
  // A relation is selected instead of elements, as on the diagram page: by one of the lines drawing it.
  let line: { relation: PortableRelation; group: SVGGElement } | null = null
  let reach: Reach = DEFAULT_REACH
  let flowOn = false

  // The keyboard reaches the elements, and then the lines, each by the first group drawing its relation; an
  // element that is also a relation's (a message drawn as its arrow) is reached as the element.
  const lineOf = new Map<string, SVGGElement>()
  for (const [group, relation] of lines) {
    if (!nodes.has(relation.artifact_id) && !lineOf.has(relation.artifact_id)) lineOf.set(relation.artifact_id, group)
  }
  const relationById = new Map([...lines.values()].map((relation) => [relation.artifact_id, relation]))
  const stops = [
    ...readingStops(nodes, (id) => {
      const element = byId.get(id)
      return element ? { name: element.name, type: element.artifact_type } : null
    }),
    ...readingStops(new Map([...lineOf].map(([id, group]) => [id, [group]])), (id) => {
      const relation = relationById.get(id)
      return relation ? { name: relation.conn_type, type: `${relation.source_name} → ${relation.target_name}` } : null
    }),
  ]

  const show = (): void => {
    for (const group of lines.keys()) group.classList.toggle('svg-conn-selected', group === line?.group)
    const reached = reachOf(selected, relations, reach, ends)
    const lit = new Set([...selected, ...reached.incoming, ...reached.outgoing])
    const flow = flowOn && flowOfferedBy(reading, reducedMotion) && selected.length > 0
      ? new Map(relations.flatMap((relation): [string, FlowOf][] => (reached.relations.has(relation.id)
        ? [[relation.id, { directed: relation.directed, target: nodes.get(relation.target) ?? [] }]] : [])))
      : null
    paintReading(svg, nodes, edges, selected.length > 0 ? { lit, relations: reached.relations, flow } : null, ink)
    for (const [id, elements] of nodes) {
      for (const element of elements) element.classList.toggle('svg-selected', selected.includes(id))
    }
    renderPanel(panel, {
      selected: elementsOf(selected), relation: line?.relation ?? null,
      incoming: elementsOf(reached.incoming), outgoing: elementsOf(reached.outgoing),
      reach, flowOn, flowOffered: flowOfferedBy(reading, reducedMotion), follows: reading.reading?.reach ?? '', terms,
    }, {
      select: (id) => select(id, false),
      reach: (next) => { reach = next; show() },
      toggleFlow: () => { flowOn = !flowOn; show() },
    })
  }
  const select = (id: string, additive: boolean): void => {
    const group = nodes.has(id) ? undefined : lineOf.get(id)
    const relation = relationById.get(id)
    if (group && relation) { selectLine(relation, group); return }
    line = null
    selected = !additive ? [id] : selected.includes(id) ? selected.filter((one) => one !== id) : [...selected, id]
    show()
  }
  /** Select the relation *group* draws, or, where it is the one selected, nothing: as the page answers a line. */
  const selectLine = (relation: PortableRelation, group: SVGGElement): void => {
    line = line?.relation.artifact_id === relation.artifact_id ? null : { relation, group }
    selected = []
    show()
  }
  const clear = (): void => { selected = []; line = null; show() }

  for (const [id, elements] of nodes) {
    for (const element of elements) {
      element.addEventListener('click', (event) => {
        event.stopPropagation()
        select(id, (event as MouseEvent).shiftKey)
      })
    }
  }
  listenToLines(lines, selectLine)
  svg.addEventListener('click', clear)
  host.addEventListener('keydown', readingKeydown({
    stops: () => stops,
    enabled: () => true,
    hasSelection: () => selected.length > 0 || line !== null,
    select,
    clear,
    frame: () => {
      const reached = reachOf(selected, relations, reach, ends)
      const extent = drawnExtentOf(line ? [line.group] : [...selected, ...reached.incoming, ...reached.outgoing]
        .flatMap((id) => nodes.get(id) ?? []))
      if (extent) picture.frame(extent)
    },
    reveal: picture.reveal,
    leave: () => host.focus({ preventScroll: true }),
  }))
  show()

  // It opens as the diagram page does, and is framed again as the window is resized until the reader moves it.
  let opened: { scale: number; tx: number; ty: number } | null = null
  const open = (): void => {
    const opening = picture.opening()
    if (!opening) return
    whole = opening.whole
    picture.apply(opening.framing)
    opened = { ...opening.framing }
  }
  new ResizeObserver(() => {
    const untouched = opened === null
      || (view.scale.value === opened.scale && view.tx.value === opened.tx && view.ty.value === opened.ty)
    if (untouched) open()
  }).observe(host)
}

start()
