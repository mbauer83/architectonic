// @vitest-environment jsdom
/**
 * Each flow an activity picture draws is selectable by its line, though PlantUML draws flows as loose strokes:
 * the element map gathers each stated flow's strokes, arrowheads and arm label into a group of its own
 * (`gatherFlowLines`), which a press selects it by, while a reading keeps fading and lighting the strokes one by one.
 *
 * Over `fixtures/merge-flow.svg`, a real render of `fixtures/merge-flow.json` (see `activityDrawnFlows.test.ts`).
 */
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { selectableLines } from '../../../lib/connectionLines'
import { selectionLinesOf } from '../../../lib/diagramViewerExtensions'
import { activityMapElements } from '../activityElementMapping'

const here = dirname(fileURLToPath(import.meta.url))
const context = JSON.parse(readFileSync(resolve(here, 'fixtures/merge-flow.json'), 'utf8')) as {
  entities: { artifact_id: string, artifact_type: string, display_alias: string, name: string }[]
  connections: { artifact_id: string, source: string, target: string, source_alias: string, target_alias: string,
    conn_type: string }[]
}
const svg = (): SVGSVGElement => new DOMParser().parseFromString(
  readFileSync(resolve(here, 'fixtures/merge-flow.svg'), 'utf8'), 'image/svg+xml').documentElement as unknown as SVGSVGElement
const flows = context.connections.filter((one) => one.conn_type !== 'step-in-lane')

describe('the flows of an activity picture', () => {
  it('are each selectable by a line of their own: every stated flow the picture draws', () => {
    const map = activityMapElements(svg(), context)

    const selected = new Set([...selectableLines(selectionLinesOf(map), context.connections).values()]
      .map((one) => one.artifact_id))

    expect(selected).toEqual(new Set([...map.edges.keys()]))
    expect(flows.every((flow) => selected.has(flow.artifact_id))).toBe(true)
  })

  it('keep their strokes in the reading\'s lines, each inside the group a press selects the flow by', () => {
    const map = activityMapElements(svg(), context)

    for (const [id, group] of map.lines ?? []) {
      const strokes = map.edges.get(id) ?? []
      expect(strokes.length).toBeGreaterThan(0)
      expect(strokes.some((stroke) => group.contains(stroke))).toBe(true)
      expect(strokes).not.toContain(group)
    }
  })

  it('are gathered once, however often the picture is mapped again', () => {
    const picture = svg()
    activityMapElements(picture, context)
    const again = activityMapElements(picture, context)

    expect(picture.querySelectorAll('g[data-flow-line]')).toHaveLength(again.lines?.size ?? -1)
    expect(picture.querySelectorAll('g[data-flow-line] g[data-flow-line]')).toHaveLength(0)
    expect(new Set(again.edges.keys())).toEqual(new Set(activityMapElements(svg(), context).edges.keys()))
  })
})
