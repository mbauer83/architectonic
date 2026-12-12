/**
 * The panel beside a portable file's picture: what is selected, what it reaches, and the reach itself.
 *
 * Every piece of stored text is written as text. Nothing here, or anywhere in this reader, writes markup:
 * the file was made elsewhere and is opened from disk, where no sanitiser sees it.
 */
import { REACH_STEPS, type Reach, type ReachSteps } from '../domain/diagramReading'
import type { PortableElement } from './portableReading'

/** What the panel shows. */
export interface PanelState {
  readonly selected: readonly PortableElement[]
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

const stepsLabel = (steps: ReachSteps): string => (steps === 'all' ? 'all' : String(steps))

const stepsControl = (label: string, current: ReachSteps, change: (steps: ReachSteps) => void): HTMLElement => {
  const select = el('select', 'pr-steps')
  for (const steps of REACH_STEPS) {
    const option = el('option', '', stepsLabel(steps))
    option.value = stepsLabel(steps)
    option.selected = steps === current
    select.append(option)
  }
  select.addEventListener('change', () => {
    change(REACH_STEPS.find((steps) => stepsLabel(steps) === select.value) ?? current)
  })
  return el('label', 'pr-reach-control', label, select)
}

const elementButton = (element: PortableElement, actions: PanelActions): HTMLElement => {
  const button = el('button', 'pr-reached',
    el('span', 'pr-name', element.name), el('span', 'pr-type', element.artifact_type))
  button.type = 'button'
  button.addEventListener('click', () => actions.select(element.artifact_id))
  return el('li', '', button)
}

const reachedList = (title: string, elements: readonly PortableElement[], actions: PanelActions): HTMLElement =>
  el('section', 'pr-list', el('h3', '', `${title} (${elements.length})`), elements.length > 0
    ? el('ul', '', ...elements.map((element) => elementButton(element, actions)))
    : el('p', 'pr-empty', 'Nothing.'))

const described = (element: PortableElement): HTMLElement => {
  const attributes = Object.entries(element.attributes)
  return el('article', 'pr-element',
    el('h2', '', element.name), el('p', 'pr-type', element.artifact_type),
    ...(element.summary ? [el('p', 'pr-summary', element.summary)] : []),
    ...(attributes.length > 0
      ? [el('dl', 'pr-attributes', ...attributes.flatMap(([name, value]) => [el('dt', '', name), el('dd', '', value)]))]
      : []))
}

/** Write *state* into *panel*, replacing what it showed. */
export const renderPanel = (panel: HTMLElement, state: PanelState, actions: PanelActions): void => {
  if (state.selected.length === 0) {
    panel.replaceChildren(el('p', 'pr-hint',
      'Select an element to read what it reaches: click it, or focus the picture and use the arrow keys and Enter. '
      + 'Shift adds to the selection; Esc clears it.'), el('p', 'pr-terms', state.terms))
    return
  }
  // Not offered under reduced motion: no flow is drawn there, still or moving.
  const flow = el('button', 'pr-flow', state.flowOn ? 'Hide flow' : 'Show flow')
  flow.type = 'button'
  flow.addEventListener('click', actions.toggleFlow)
  panel.replaceChildren(
    ...state.selected.map(described),
    el('div', 'pr-reach',
      stepsControl('Leads here', state.reach.incoming, (incoming) => actions.reach({ ...state.reach, incoming })),
      stepsControl('Leads on', state.reach.outgoing, (outgoing) => actions.reach({ ...state.reach, outgoing })),
      ...(state.flowOffered ? [flow] : [])),
    ...(state.follows ? [el('p', 'pr-follows', state.follows)] : []),
    reachedList('Leads here', state.incoming, actions),
    reachedList('Leads on', state.outgoing, actions),
    el('p', 'pr-terms', state.terms),
  )
}
