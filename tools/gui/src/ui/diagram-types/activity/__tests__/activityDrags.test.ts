/**
 * Dragging on the activity canvas (AC-5, AC-20, AC-21, AC-26): a lane header reorders its lane; a step dragged onto
 * another "+" moves in the flow, where it left joined; a step dragged sideways changes its lane; a drag from a loose
 * end's stub onto a step reconnects it. What each drag says, and the commands its release makes.
 */
import { describe, expect, it } from 'vitest'
import type { PictureReading } from '../../../../domain/canvasPicture'
import { structureContent } from '../../../../domain/structureOffers'
import type { CanvasGesture, CanvasWhere, GestureAt } from '../../../lib/structureCanvases'
import { activityPressAt } from '../activityGestures'
import { diagram, edge, plus, session } from './fixtures/activitySession'

const at = { x: 0, y: 0 }
const box = (x: number, y = 100, width = 40, height = 20) => ({ x, y, width, height })
const reading: PictureReading = {
  places: [
    { node: 'you', kind: 'swimlane', box: box(0, 0, 200, 20) },
    { node: 'sys', kind: 'swimlane', box: box(200, 0, 200, 20) },
    { node: 'you', kind: 'swimlane', box: box(0, 0, 200, 600) },
    { node: 'sys', kind: 'swimlane', box: box(200, 0, 200, 600) },
    { node: 'a1', kind: 'action', box: box(50) }, { node: 'a2', kind: 'action', box: box(250) },
    { node: 'd1', kind: 'decision', box: box(250, 200) },
  ],
  points: [],
}
const placeOf = (node: string) => reading.places.find((one) => one.node === node) ?? null
const pressed = (node: string, content = diagram(), looseEnd?: string): CanvasGesture => {
  const gesture = activityPressAt({ place: placeOf(node), point: null, ...(looseEnd ? { looseEnd } : {}) }, at,
    reading, session(content))
  if (!gesture) throw new Error('no drag starts there')
  return gesture
}
const over = (gesture: CanvasGesture, where: CanvasWhere): GestureAt | null => gesture.over(where, at)
const commands = (meant: GestureAt | null) => (meant && 'says' in meant && 'commands' in meant.release
  ? meant.release.commands : null)

describe('a step dragged onto another "+" (AC-21)', () => {
  it('moves in the flow, and where it left is joined', () => {
    const meant = over(pressed('a2'), { place: null, point: plus('step-flow-a3-a4', 'sys') })

    expect(meant && 'says' in meant ? meant.says : null)
      .toBe('‘Check’ moves here, in sys; where it left, ‘Ask’ flows on to ‘Valid’')
    expect(commands(meant)).toEqual([
      { op: 'diagram.part.disconnect', link: 'step-flow-a1-a2' },
      { op: 'diagram.part.disconnect', link: 'step-flow-a2-d1' },
      { op: 'diagram.part.disconnect', link: 'step-flow-a3-a4' },
      { op: 'diagram.part.connect', link: 'a1-flow-1', connection: 'step-flow', source: 'a1', target: 'd1' },
      { op: 'diagram.part.connect', link: 'a3-flow-2', connection: 'step-flow', source: 'a3', target: 'a2' },
      { op: 'diagram.part.connect', link: 'a2-flow-3', connection: 'step-flow', source: 'a2', target: 'a4' },
    ])
  })

  it('moves into the "+"s own lane where it sits in another', () => {
    const into = commands(over(pressed('a2'), { place: null, point: plus('step-flow-a3-a4', 'you') }))

    expect(into?.at(-1)).toMatchObject({ op: 'diagram.part.move', node: 'a2',
      ends: [{ connection: 'step-in-lane', node: 'you' }] })
  })

  it('means nothing on a "+" next to where it already is', () => {
    expect(over(pressed('a2'), { place: null, point: plus('step-flow-a2-d1', 'sys') })).toBeNull()
  })

  it('refuses a step that is not in a plain chain, saying why', () => {
    const meant = over(pressed('d1'), { place: null, point: plus('step-flow-a1-a2', 'sys') })

    expect(meant && 'refused' in meant ? meant.refused : null)
      .toBe('‘Valid’ has arms: only a step with one way in and one way on moves along the flow')
  })
})

describe('a drag from a loose end\'s stub (AC-26)', () => {
  /** "Fix" lost its way on: the flow from it to "Store" is gone. */
  const loose = () => {
    const content = diagram()
    return structureContent({ swimlane: [{ id: 'you', label: 'You' }, { id: 'sys', label: 'System' }],
      action: content.nodes.filter((one) => one.kind === 'action').map((one) => ({ id: one.id, ...one.fields })),
      decision: [{ id: 'd1', condition: 'Valid', then_label: 'yes', else_label: 'no' }] },
    [edge('step-in-lane', 'a1', 'you'), ...['a2', 'd1', 'a3', 'a4'].map((one) => edge('step-in-lane', one, 'sys')),
      edge('step-flow', 'a1', 'a2'), edge('step-flow', 'a2', 'd1'), edge('step-then', 'd1', 'a3'),
      edge('step-else', 'd1', 'a4')])
  }

  it('onto a step connects the loose end to it', () => {
    const meant = over(pressed('a3', loose(), 'a3'), { place: placeOf('a2'), point: null })

    expect(meant && 'says' in meant ? meant.says : null).toBe('‘Fix’ flows on to ‘Check’')
    expect(commands(meant)).toEqual([
      { op: 'diagram.part.connect', link: 'a3-flow-1', connection: 'step-flow', source: 'a3', target: 'a2' }])
  })

  it('means nothing over the loose end itself or the paper', () => {
    expect(over(pressed('a3', loose(), 'a3'), { place: null, point: null })).toBeNull()
    expect(over(pressed('a3', loose(), 'a3'), { place: { node: 'a3', kind: 'action', box: box(0) }, point: null }))
      .toBeNull()
  })

  it('from a decision that lost an arm, grows that arm back to the step', () => {
    const content = diagram()
    const armless = { ...content, links: content.links.filter((one) => one.id !== 'step-else-d1-a4') }

    expect(commands(over(pressed('d1', armless, 'd1'), { place: placeOf('a2'), point: null }))).toEqual([
      { op: 'diagram.part.connect', link: 'd1-flow-1', connection: 'step-else', source: 'd1', target: 'a2' }])
  })
})
