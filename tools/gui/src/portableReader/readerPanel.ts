/**
 * What a portable file draws beside and over its picture: the panel — what is selected, the reach, the flow, and
 * what the reach finds — and the window's zoom cluster and hint.
 *
 * The diagram page's controls, drawn without Vue: the same structure and classes as `ReadingReachControl`,
 * `ReadingFlowToggle`, `DiagramReaderPanel` and `DiagramViewportControls`, in the same words (`readingWords`),
 * styled by the same sheets (`reader.css` imports them).
 *
 * Every piece of stored text is written as text. Nothing here, or anywhere in this reader, writes markup:
 * the file was made elsewhere and is opened from disk, where no sanitiser sees it.
 */
import { connectionTypeLabel } from '../domain/connectionTypeLabel'
import { bodyBelowARestatedTitle } from '../domain/restatedTitle'
import { REACH_STEPS, type Reach } from '../domain/diagramReading'
import { zoomInKeyName, type KeyScheme } from '../ui/lib/keyboardScheme'
import { BUTTON_STEP } from '../ui/lib/pictureWindow'
import {
  DRAWN_HERE, FLOW_WORDS, MODEL_CORRESPONDENCE, NOTHING_REACHED, REACH_WAYS, RELATION_WORDS, VIEW_HINT, ZOOM_WORDS,
  lineFacts, reachedCount, stepsWord,
} from '../ui/lib/readingWords'
import type { PortableCorrespondence, PortableElement, PortableRelation } from './portableReading'

/** What the panel shows. */
export interface PanelState {
  readonly selected: readonly PortableElement[]
  /** The relation selected instead of elements, shown as the diagram page shows one; null where none is. */
  readonly relation: PortableRelation | null
  readonly incoming: readonly PortableElement[]
  readonly outgoing: readonly PortableElement[]
  readonly reach: Reach
  readonly flowOn: boolean
  readonly flowOffered: boolean
  /** What a reach follows on a diagram of the type, as the page says it; empty where the file states none. */
  readonly follows: string
  readonly terms: string
}

/** What the panel's controls do. */
export interface PanelActions {
  readonly select: (id: string) => void
  readonly reach: (reach: Reach) => void
  readonly toggleFlow: () => void
}

type Child = Node | string

const el = <K extends keyof HTMLElementTagNameMap>(
  tag: K, className: string, ...children: Child[]
): HTMLElementTagNameMap[K] => {
  const element = document.createElement(tag)
  if (className) element.className = className
  element.append(...children.map((child) => (typeof child === 'string' ? document.createTextNode(child) : child)))
  return element
}

/** A button that does *press*, with *about* as its attributes; a press is the button's, never the picture's. */
const button = (
  className: string, children: readonly Child[], press: () => void, about: Readonly<Record<string, string>> = {},
): HTMLButtonElement => {
  const made = el('button', className, ...children)
  made.type = 'button'
  for (const [name, value] of Object.entries(about)) made.setAttribute(name, value)
  made.addEventListener('click', (event) => { event.stopPropagation(); press() })
  return made
}

/** The reach, a row each way of segmented steps, as `ReadingReachControl` draws it. */
const reachRows = (reach: Reach, actions: PanelActions): HTMLElement[] => REACH_WAYS.map(([way, label]) => {
  const steps = el('span', 'seg', ...REACH_STEPS.map((step) => button('', [stepsWord(step)],
    () => actions.reach({ ...reach, [way]: step }),
    { 'aria-pressed': String(reach[way] === step), 'data-reach': `${way}:${step}` })))
  steps.setAttribute('role', 'group')
  steps.setAttribute('aria-label', `${label} reach`)
  return el('div', 'row', el('span', 'lbl', label), steps)
})

/** The flow toggle, as `ReadingFlowToggle` draws it. Not offered under reduced motion: no flow is drawn there. */
const flowRow = (flowOn: boolean, actions: PanelActions): HTMLElement => el('div', 'row',
  el('span', 'lbl', FLOW_WORDS.label),
  button('flow-toggle', [flowOn ? FLOW_WORDS.on : FLOW_WORDS.off], actions.toggleFlow,
    { 'aria-pressed': String(flowOn), title: FLOW_WORDS.title, 'data-testid': 'reader-flow' }))

const reachedRow = (element: PortableElement, actions: PanelActions): HTMLElement => el('li', '',
  button('pr-reached', [el('span', 'pr-name', element.name), el('span', 'pr-type', element.artifact_type)],
    () => actions.select(element.artifact_id)))

/** What the reach finds along what the picture draws, under the page's headings. */
const drawnList = (state: PanelState, actions: PanelActions): HTMLElement => {
  const ways = REACH_WAYS.flatMap(([way, label]) => (state[way].length > 0
    ? [el('p', 'sub', label), el('ul', '', ...state[way].map((element) => reachedRow(element, actions)))]
    : []))
  const section = el('section', 'pr-list',
    el('h3', '', `${DRAWN_HERE} `, el('span', 'cnt', reachedCount(state.incoming.length, state.outgoing.length))),
    ...(ways.length > 0 ? ways : [el('p', 'pr-empty', NOTHING_REACHED)]))
  section.setAttribute('data-testid', 'reader-drawn')
  return section
}

/** What the sidebar's chips show of an element: its domain and status, where the file states them. */
const standing = (element: PortableElement): HTMLElement[] => {
  const chips = [element.domain, element.status].filter((word) => word !== '')
  return chips.length > 0 ? [el('p', 'pr-standing', ...chips.map((word) => el('span', 'pr-chip', word)))] : []
}

/**
 * Its body as the sidebar shows it, below a first heading restating its name, written as text: the file is read
 * from disk, where no sanitiser sees it. A file written before bodies were carried shows the summary it has.
 */
const body = (element: PortableElement): HTMLElement[] => {
  const shown = bodyBelowARestatedTitle(element.content, element.name).trim() || element.summary
  return shown ? sectioned(shown) : []
}

/** A markdown heading line: its words are the heading's text. */
const HEADING = /^#{2,6}\s+(.*)$/

/** *text* as paragraphs of text under its headings' words; nothing else in it is read as markdown. */
const sectioned = (text: string): HTMLElement[] => text.split(/\n(?=#{2,6}\s)/).flatMap((part) => {
  const [first = '', ...rest] = part.split('\n')
  const heading = HEADING.exec(first)
  const prose = (heading ? rest.join('\n') : part).trim()
  return [
    ...(heading ? [el('h4', 'pr-section', heading[1] ?? '')] : []),
    ...(prose ? [el('p', 'pr-summary', prose)] : []),
  ]
})

const attributeList = (element: PortableElement): HTMLElement[] => {
  const attributes = Object.entries(element.attributes)
  return attributes.length > 0
    ? [el('dl', 'pr-attributes', ...attributes.flatMap(([name, value]) => [el('dt', '', name), el('dd', '', value)]))]
    : []
}

const facts = (element: PortableElement): HTMLElement[] =>
  [el('h2', '', element.name), el('p', 'pr-type', element.artifact_type), ...standing(element), ...body(element),
    ...attributeList(element)]

/** One correspondence: its kind, and the bound element as the sidebar describes one. */
const corresponding = (item: PortableCorrespondence): HTMLElement =>
  el('li', '', el('span', 'pr-chip pr-kind', item.kind), el('article', 'pr-element pr-bound', ...facts(item.element)))

const correspondenceList = (element: PortableElement): HTMLElement[] => (element.correspondences.length > 0
  ? [el('section', 'pr-correspondences', el('h3', '', MODEL_CORRESPONDENCE),
    el('ul', '', ...element.correspondences.map(corresponding)))]
  : [])

const described = (element: PortableElement): HTMLElement =>
  el('article', 'pr-element', ...facts(element), ...correspondenceList(element))

/**
 * A selected relation, as the diagram page's sidebar shows one: its type, its ends, its description, what its line
 * states (`lineFacts`) and its diagram label.
 */
const relationRead = (relation: PortableRelation): HTMLElement => {
  const facts = [...lineFacts(relation),
    ...(relation.edge_label_override ? [[RELATION_WORDS.label, relation.edge_label_override] as const] : [])]
  const read = el('article', 'pr-element pr-relation',
    el('h2', '', connectionTypeLabel(relation.conn_type)),
    el('p', 'pr-ends', RELATION_WORDS.ends(relation.source_name, relation.target_name)),
    ...(relation.content_text.trim() ? [el('p', 'pr-summary', relation.content_text)] : []),
    ...(facts.length > 0
      ? [el('dl', 'pr-attributes', ...facts.flatMap(([name, words]) => [el('dt', '', name), el('dd', '', words)]))]
      : []))
  read.setAttribute('data-testid', 'reader-relation')
  return read
}

/** Write *state* into *panel*, replacing what it showed. */
export const renderPanel = (panel: HTMLElement, state: PanelState, actions: PanelActions): void => {
  if (state.relation) {
    panel.replaceChildren(relationRead(state.relation), el('p', 'pr-terms', state.terms))
    return
  }
  if (state.selected.length === 0) {
    panel.replaceChildren(el('p', 'pr-hint',
      'Select an element to read what it reaches, or a line to read its relation: click it, or focus the picture '
      + 'and use the arrow keys and Enter. Shift adds to the selection; R steps through the focused element\'s '
      + 'relations; Esc clears it.'),
    el('p', 'pr-terms', state.terms))
    return
  }
  panel.replaceChildren(
    ...state.selected.map(described),
    el('div', 'pr-reach', ...reachRows(state.reach, actions),
      ...(state.flowOffered ? [flowRow(state.flowOn, actions)] : [])),
    ...(state.follows ? [el('p', 'pr-follows', state.follows)] : []),
    drawnList(state, actions),
    el('p', 'pr-terms', state.terms),
  )
}

/** What the zoom cluster does. */
export interface WindowActions {
  readonly zoomBy: (factor: number) => void
  readonly fitWhole: () => void
}

/**
 * The window's zoom cluster and its hint, over *host*, as `DiagramViewportControls` draws them; `show` writes the
 * zoom they report, and names the zoom-in key for the keyboard the reader has.
 */
export const windowControls = (host: HTMLElement, actions: WindowActions) => {
  const percent = el('output', 'zoom-cluster__percent')
  percent.setAttribute('data-testid', 'zoom-percent')
  const zoomIn = button('', [ZOOM_WORDS.in.glyph], () => actions.zoomBy(BUTTON_STEP),
    { 'aria-label': ZOOM_WORDS.in.label, 'data-testid': 'zoom-in' })
  const cluster = el('div', 'zoom-cluster',
    button('', [ZOOM_WORDS.out.glyph], () => actions.zoomBy(1 / BUTTON_STEP),
      { title: ZOOM_WORDS.out.title, 'aria-label': ZOOM_WORDS.out.label, 'data-testid': 'zoom-out' }),
    percent, zoomIn,
    button('', [ZOOM_WORDS.fit.glyph], actions.fitWhole,
      { title: ZOOM_WORDS.fit.title, 'aria-label': ZOOM_WORDS.fit.label, 'data-testid': 'zoom-fit' }))
  cluster.setAttribute('role', 'group')
  cluster.setAttribute('aria-label', ZOOM_WORDS.group)
  cluster.setAttribute('data-testid', 'zoom-cluster')
  const hint = el('div', 'zoom-hint', VIEW_HINT)
  hint.setAttribute('data-testid', 'viewport-hint')
  host.append(cluster, hint)
  return {
    show: (scale: number, scheme: KeyScheme): void => {
      percent.textContent = `${Math.round(scale * 100)}%`
      zoomIn.title = ZOOM_WORDS.in.title(zoomInKeyName(scheme))
    },
  }
}
