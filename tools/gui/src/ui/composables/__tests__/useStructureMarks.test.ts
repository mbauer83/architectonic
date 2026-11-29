import { describe, expect, it } from 'vitest'
import type { PictureReading } from '../../../domain/canvasPicture'
import type { CanvasSession, GestureAt, StructureCanvas } from '../../lib/structureCanvases'
import { useStructureMarks } from '../useStructureMarks'

const reading: PictureReading = {
  places: [{ node: 'doc', kind: 'card', box: { x: 0, y: 0, width: 100, height: 50 } }], points: [],
}
const handle = { node: 'doc', handle: 'e' as const, at: { x: 100, y: 25 } }
const canvas = { handles: () => [handle] } as unknown as StructureCanvas
const session = {} as CanvasSession

const marksWith = (meaning: GestureAt | null) => useStructureMarks({
  reading: () => reading, canvas: () => canvas, session: () => session, selected: () => ['doc'],
  breaches: () => [{ defect: 'two shapes drawn over each other', nodes: ['doc'], areas: [] }],
  meaning: () => meaning, dropping: () => null,
}).value

describe('what a structure canvas marks', () => {
  it('marks a breach on its card and shows the selection’s handles while nothing is dragged', () => {
    expect(marksWith(null)).toEqual([{ box: reading.places[0].box, tone: 'breach' }, { handle, tone: 'handle' }])
  })

  it('hides the handles while a drag is under way', () => {
    const dragging: GestureAt = { says: 'Move Doc', marks: [], release: { commands: [] } }

    expect(marksWith(dragging).some((mark) => mark.tone === 'handle')).toBe(false)
  })
})
