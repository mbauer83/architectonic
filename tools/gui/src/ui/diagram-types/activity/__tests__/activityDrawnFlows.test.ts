// @vitest-environment jsdom
/**
 * The flows an activity's picture draws: a branching step's merge edge is drawn from each arm's end.
 *
 * `fixtures/merge-flow.svg` is a real render (PlantUML 1.2026.3) of `fixtures/merge-flow.json`: "In stock?"
 * opens *yes* (Pack parcel, then Wrap gift) and *no* (Refuse order), and its merge edge leads to Ship parcel.
 * Read as stated, selecting Ship parcel reached the decision, which no line joins to it, and left the two steps
 * whose lines run into it dimmed, with those lines at full strength.
 */
import { readFileSync } from 'node:fs'
import { dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { describe, expect, it } from 'vitest'
import { reachOf } from '../../../../domain/diagramReading'
import { activityReading, drawnActivityFlows, mergedFlowId, type ActivityFlow } from '../activityDrawnFlows'
import { paintReading } from '../../../lib/diagramReadingPaint'
import { activityMapElements } from '../activityElementMapping'
import { readingLinesOf } from '../../../lib/diagramViewerExtensions'

const flow = (artifact_id: string, conn_type: string, source: string, target: string): ActivityFlow =>
  ({ artifact_id, conn_type, source, target })
const KINDS: Record<string, string> = { d: 'decision', s: 'switch', f: 'fork', j: 'fork', e: 'end', inner: 'decision' }
const kindOf = (id: string): string => KINDS[id] ?? 'action'
const drawn = (flows: readonly ActivityFlow[]) =>
  drawnActivityFlows(flows, kindOf).map(({ artifact_id, source, target }) => `${artifact_id}:${source}>${target}`)

describe('drawnActivityFlows', () => {
  it('draws a decision\'s merge edge from the end of each arm', () => {
    expect(drawn([
      flow('t', 'step-then', 'd', 'a'), flow('f', 'step-flow', 'a', 'b'), flow('e', 'step-else', 'd', 'c'),
      flow('m', 'step-flow', 'd', 'x'),
    ])).toEqual(['t:d>a', 'f:a>b', 'e:d>c', `${mergedFlowId('m', 'b')}:b>x`, `${mergedFlowId('m', 'c')}:c>x`])
  })

  it('draws it from the decision itself where it has no else arm, which falls through', () => {
    expect(drawn([flow('t', 'step-then', 'd', 'a'), flow('m', 'step-flow', 'd', 'x')]))
      .toEqual(['t:d>a', `${mergedFlowId('m', 'd')}:d>x`, `${mergedFlowId('m', 'a')}:a>x`])
  })

  it('draws nothing into the merge from an arm that ends, goes back, or flows on into it itself', () => {
    expect(drawn([
      flow('t', 'step-then', 'd', 'e'), flow('ei', 'step-elseif', 'd', 'a'), flow('back', 'step-flow', 'a', 'a0'),
      flow('a0', 'step-flow', 'a0', 'a'), flow('e2', 'step-else', 'd', 'c'), flow('own', 'step-flow', 'c', 'x'),
      flow('m', 'step-flow', 'd', 'x'),
    ])).toEqual(['t:d>e', 'ei:d>a', 'back:a>a0', 'a0:a0>a', 'e2:d>c', 'own:c>x'])
  })

  it('falls through a nested branching step that has no merge edge of its own', () => {
    expect(drawn([
      flow('t', 'step-then', 'd', 'inner'), flow('it', 'step-then', 'inner', 'p'), flow('ie', 'step-else', 'inner', 'q'),
      flow('e', 'step-else', 'd', 'c'), flow('m', 'step-flow', 'd', 'x'),
    ]).filter((one) => one.endsWith('>x'))).toEqual([
      `${mergedFlowId('m', 'p')}:p>x`, `${mergedFlowId('m', 'q')}:q>x`, `${mergedFlowId('m', 'c')}:c>x`,
    ])
  })

  it('leaves a fork used as a join alone: it opens no arms, so its flow on is its own', () => {
    expect(drawn([
      flow('b1', 'step-fork-branch', 'f', 'a'), flow('b2', 'step-fork-branch', 'f', 'b'),
      flow('ja', 'step-flow', 'a', 'j'), flow('jb', 'step-flow', 'b', 'j'), flow('on', 'step-flow', 'j', 'x'),
    ])).toEqual(['b1:f>a', 'b2:f>b', 'ja:a>j', 'jb:b>j', 'on:j>x'])
  })
})

const here = dirname(fileURLToPath(import.meta.url))
const context = JSON.parse(readFileSync(resolve(here, 'fixtures/merge-flow.json'), 'utf8')) as {
  entities: { artifact_id: string, artifact_type: string, display_alias: string, name: string }[]
  connections: { artifact_id: string, source: string, target: string, source_alias: string, target_alias: string,
    conn_type: string }[]
}
const svg = (): SVGSVGElement => new DOMParser().parseFromString(
  readFileSync(resolve(here, 'fixtures/merge-flow.svg'), 'utf8'), 'image/svg+xml').documentElement as unknown as SVGSVGElement
const idOf = (name: string): string => context.entities.find((entity) => entity.name === name)?.artifact_id ?? ''
const FOLLOWS = { reach: '', flow: false, follows: ['step-flow', 'step-then', 'step-else'] }

describe('reading past a merge on a real picture', () => {
  const map = activityMapElements(svg(), { entities: context.entities, connections: context.connections })
  const { nodes } = map
  const edges = readingLinesOf(map)
  const read = activityReading({ entities: context.entities, connections: context.connections, undirected: new Set() },
    FOLLOWS)

  it('reaches the steps whose lines run into the merge, and not the decision above it', () => {
    const reached = reachOf([idOf('Ship parcel')], read.relations, { incoming: 1, outgoing: 0 })
    expect([...reached.incoming].sort()).toEqual([idOf('Wrap gift'), idOf('Refuse order')].sort())
    expect(reached.incoming).not.toContain(idOf('In stock?'))
  })

  it('shows both ends of every line it shows', () => {
    for (const from of ['Ship parcel', 'Wrap gift', 'Refuse order', 'In stock?']) {
      const selection = [idOf(from)]
      const reached = reachOf(selection, read.relations, { incoming: 1, outgoing: 1 })
      const lit = new Set([...selection, ...reached.incoming, ...reached.outgoing])
      for (const relation of read.relations.filter((one) => reached.relations.has(one.id))) {
        expect(edges.get(relation.id)?.length ?? 0, `${from}: ${relation.id}`).toBeGreaterThan(0)
        expect(lit.has(relation.source) && lit.has(relation.target)).toBe(true)
        expect(nodes.has(relation.source) && nodes.has(relation.target)).toBe(true)
      }
    }
  })

  it('matches every line into the merge to a flow drawn there, and files them all under the merge edge', () => {
    const merged = read.relations.filter((relation) => relation.target === idOf('Ship parcel'))
    expect(merged).toHaveLength(2)
    for (const relation of merged) expect(edges.get(relation.id)?.length ?? 0).toBeGreaterThan(0)
    // Selecting a line into the merge selects the connection the diagram states: the decision's merge edge.
    const mergeEdge = context.connections.find((one) => one.conn_type === 'step-flow'
      && one.source === idOf('In stock?') && one.target === idOf('Ship parcel'))!
    const filed = new Set(map.edges.get(mergeEdge.artifact_id))
    for (const relation of merged) for (const line of edges.get(relation.id)!) expect(filed.has(line)).toBe(true)
  })

  it('steps back every stroke a reading does not cross, the ones no flow is drawn along included', () => {
    const picture = svg()
    const map = activityMapElements(picture, { entities: context.entities, connections: context.connections })
    expect(map.ink?.length ?? 0).toBeGreaterThan(0)
    // No relation is named for them: nothing that walks the relations, or selects one, meets them.
    expect([...map.edges.keys()].every((id) => context.connections.some((one) => one.artifact_id === id))).toBe(true)
    const selection = [idOf('Ship parcel')]
    const reached = reachOf(selection, read.relations, { incoming: 1, outgoing: 1 })
    paintReading(picture, map.nodes, map.edges, {
      lit: new Set([...selection, ...reached.incoming, ...reached.outgoing]), relations: reached.relations, flow: null,
    }, map.ink)
    const strokes = [...picture.querySelectorAll('line[style*="stroke-width:1"]')]
    expect(strokes.length).toBeGreaterThan(0)
    for (const stroke of strokes) expect(stroke.getAttribute('class') ?? '').toMatch(/reading-(lit|dim)/)
  })
})

/**
 * `fixtures/fork-join.svg` is a real render (PlantUML 1.2026.3) of `fixtures/fork-join.json`: "Take order" flows into
 * the fork "split", whose arms Pack parcel and Send bill join at a bar no node names, before Ship parcel and the end
 * "done". The arms' lines ran into the join bar and on from it unmatched, so a reach across the fork's merge edge
 * lit neither; the bar, the start and the end's inner dot stood at full strength whatever was read.
 */
const forkContext = JSON.parse(readFileSync(resolve(here, 'fixtures/fork-join.json'), 'utf8')) as typeof context
const forkSvg = (): SVGSVGElement => new DOMParser().parseFromString(
  readFileSync(resolve(here, 'fixtures/fork-join.svg'), 'utf8'), 'image/svg+xml').documentElement as unknown as SVGSVGElement
const forkId = (alias: string): string => forkContext.entities.find((entity) => entity.display_alias === alias)
  ?.artifact_id ?? ''
const FORK_FOLLOWS = { ...FOLLOWS, follows: ['step-flow', 'step-fork-branch'] }

describe('reading through a fork\'s join bar on a real picture', () => {
  const read = activityReading({ entities: forkContext.entities, connections: forkContext.connections,
    undirected: new Set() }, FORK_FOLLOWS)
  const paintedFrom = (alias: string): SVGSVGElement => {
    const picture = forkSvg()
    const map = activityMapElements(picture, { entities: forkContext.entities, connections: forkContext.connections })
    const selection = [forkId(alias)]
    const reached = reachOf(selection, read.relations, { incoming: 1, outgoing: 1 })
    paintReading(picture, map.nodes, readingLinesOf(map), {
      lit: new Set([...selection, ...reached.incoming, ...reached.outgoing]), relations: reached.relations, flow: null,
    }, map.ink)
    return picture
  }
  const bars = (picture: SVGSVGElement) => [...picture.querySelectorAll('rect[fill="#555555"]')]

  it('matches each arm\'s line through the join bar to the flow drawn from its end', () => {
    const map = activityMapElements(forkSvg(), { entities: forkContext.entities, connections: forkContext.connections })
    const lines = readingLinesOf(map)
    const merged = read.relations.filter((relation) => relation.target === forkId('ship'))
    expect(merged.map((relation) => relation.source).sort()).toEqual([forkId('pack'), forkId('bill')].sort())
    for (const relation of merged) {
      const ink = lines.get(relation.id) ?? []
      expect(ink.length, relation.id).toBeGreaterThan(0)
      // The run goes through the join bar, which is part of it.
      expect(ink.some((element) => element.tagName === 'rect'), relation.id).toBe(true)
    }
  })

  it('lights the join bar with the arms read across it, and fades it when none is', () => {
    const across = paintedFrom('ship')
    const [, join] = bars(across)
    expect(join.getAttribute('class')).toContain('reading-lit')
    const before = paintedFrom('take')
    expect(bars(before)[1].getAttribute('class')).toContain('reading-dim')
  })

  it('fades the start always, and an end with its inner dot unless the end is reached', () => {
    const picture = paintedFrom('take')
    const circles = [...picture.querySelectorAll('ellipse')]
    expect(circles.length).toBe(3)
    for (const circle of circles) expect(circle.getAttribute('class') ?? '', circle.outerHTML).toContain('reading-dim')
    const reached = paintedFrom('ship')
    const [start, ...end] = [...reached.querySelectorAll('ellipse')]
    expect(start.getAttribute('class')).toContain('reading-dim')
    for (const part of end) expect(part.getAttribute('class') ?? '').not.toContain('reading-dim')
  })

  it('makes the end\'s inner dot part of the end, so a click on its middle selects it', () => {
    const map = activityMapElements(forkSvg(), { entities: forkContext.entities, connections: forkContext.connections })
    expect(map.nodes.get(forkId('done'))?.map((element) => element.getAttribute('rx'))).toEqual(['11', '6'])
  })
})
