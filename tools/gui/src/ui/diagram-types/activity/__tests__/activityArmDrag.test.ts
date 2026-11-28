/**
 * Re-pointing a decision's arm by dragging its end on the picture (AC-17): a press where the arm arrives at its step
 * picks the arm up; over another step it says where the arm would go and releases the same commands the menu's
 * "Point an arm elsewhere" makes; a target the server warns would make a loop the drawing cannot express (W049) is
 * taken with the warning said and marked, as the menu takes it (a warning never blocks, CC-B8). A press anywhere else
 * on the step still drags the step.
 */
import { describe, expect, it } from 'vitest'
import type { PictureReading } from '../../../../domain/canvasPicture'
import type { AddEntry } from '../../../../domain/partCommands'
import type { CanvasSession, GestureAt } from '../../../lib/structureCanvases'
import { activityPressAt } from '../activityGestures'
import { diagram, session } from './fixtures/activitySession'

const box = (x: number, y: number) => ({ x, y, width: 40, height: 20 })
const reading: PictureReading = {
  places: [
    { node: 'a2', kind: 'action', box: box(250, 100) }, { node: 'd1', kind: 'decision', box: box(250, 200) },
    { node: 'a3', kind: 'action', box: box(200, 300) }, { node: 'a4', kind: 'action', box: box(300, 400) },
    { node: 'a1', kind: 'action', box: box(50, 100) },
  ],
  points: [],
}
const placeOf = (node: string) => reading.places.find((one) => one.node === node) ?? null
/** Where the picture draws the then-arm arriving at ‘Fix’: the middle of its top edge. */
const thenEnd = { x: 220, y: 300 }

const judged = (warnings: Readonly<Record<string, string>>): CanvasSession => ({
  ...session(diagram()),
  judge: (entries: readonly AddEntry[]) => Promise.resolve(entries.map((entry) => {
    const target = entry.commands.find((one) => one.op === 'diagram.part.connect')
    return target && 'target' in target ? warnings[String(target.target)] ?? null : null
  })),
})

const said = (meant: GestureAt | null) => (meant && 'says' in meant ? meant.says : meant?.refused ?? null)

describe('dragging the end of an arm (AC-17)', () => {
  it('points the arm at the step it is dropped on, as the menu does', async () => {
    const drag = activityPressAt({ place: placeOf('a3'), point: null }, thenEnd, reading, judged({}))
    await Promise.resolve()

    const meant = drag?.over({ place: placeOf('a1'), point: null }, { x: 60, y: 110 }) ?? null

    expect(said(meant)).toBe('yes → ‘Ask’')
    expect(meant && 'says' in meant && 'commands' in meant.release ? meant.release.commands : null).toEqual([
      { op: 'diagram.part.disconnect', link: 'step-then-d1-a3' },
      { op: 'diagram.part.connect', link: 'd1-step-then-1', connection: 'step-then', source: 'd1', target: 'a1' },
    ])
    expect(meant?.marks).toEqual([{ box: box(50, 100), tone: 'target' }])
  })

  it('takes a target the server warns of, saying the warning with where the arm goes (CC-B8)', async () => {
    const drag = activityPressAt({ place: placeOf('a3'), point: null }, thenEnd, reading,
      judged({ a1: 'W049 · this loop cannot be drawn: it crosses lanes' }))
    await new Promise((resolve) => setTimeout(resolve, 0))

    const meant = drag?.over({ place: placeOf('a1'), point: null }, { x: 60, y: 110 }) ?? null

    expect(said(meant)).toMatch(/→ .* · W049 · this loop cannot be drawn: it crosses lanes$/)
    expect(meant?.marks).toEqual([{ box: box(50, 100), tone: 'breach' }])
    expect(meant && 'release' in meant && 'commands' in meant.release && meant.release.commands.length)
      .toBeGreaterThan(0)
  })

  it('leaves a press elsewhere on the step to drag the step', () => {
    const drag = activityPressAt({ place: placeOf('a3'), point: null }, { x: 220, y: 312 }, reading, judged({}))
    expect(said(drag?.over({ place: placeOf('a1'), point: null }, { x: 60, y: 110 }) ?? null)).not.toBe('yes → ‘Ask’')
  })
})
