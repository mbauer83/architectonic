/**
 * The line of each flow an activity picture draws, for a press to select it by.
 *
 * PlantUML draws an activity's flows as loose strokes and arrowheads, with no group of their own: the element map
 * finds which of them each stated flow runs along (`activityMapElements`), and a selection needs a group to hear
 * a press on them and to be drawn selected. Each flow's strokes, arrowheads and label are gathered here into a
 * group of its own, drawn where they were drawn and over what they were drawn beside. A stroke two flows run
 * along stays with the first, as a line two relations claim does (`selectableLines`).
 *
 * The strokes stay the flow's in the element map's `edges`, which a reading fades and lights one by one, so a
 * flow walked in another's place (`walked`) is lit along strokes gathered into the other's group.
 */

/** The attribute a gathered flow's group carries. */
const FLOW_LINE = 'data-flow-line'

const SVG = 'http://www.w3.org/2000/svg'

/** Put back what an earlier gathering moved, and drop what was laid over it, so a picture mapped again starts bare. */
const scatter = (svg: Element): void => {
  for (const group of Array.from(svg.querySelectorAll(`g[${FLOW_LINE}]`))) {
    for (const overlay of Array.from(group.querySelectorAll(':scope > [data-stroke-overlay]'))) overlay.remove()
    group.replaceWith(...Array.from(group.childNodes))
  }
}

/** Gather each flow's own drawn parts, by its id in *edges*, into a group; the group of each flow, by that id. */
export const gatherFlowLines = (svg: Element, edges: ReadonlyMap<string, readonly Element[]>):
  Map<string, SVGGElement> => {
  scatter(svg)
  const claimed = new Set<Element>()
  const lines = new Map<string, SVGGElement>()
  for (const [id, drawn] of edges) {
    const own = drawn.filter((element) => !claimed.has(element))
    const parent = own[0]?.parentElement
    if (!parent) continue
    const group = document.createElementNS(SVG, 'g')
    group.setAttribute(FLOW_LINE, '')
    parent.appendChild(group)
    for (const element of own) {
      claimed.add(element)
      group.appendChild(element)
    }
    lines.set(id, group)
  }
  return lines
}
